import os
import re
import json
import pickle
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
from google import genai
from google.genai.errors import ServerError
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from google.auth.transport.requests import Request
from database import create_table, save_meeting

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


SCOPES = ['https://www.googleapis.com/auth/calendar']

def get_calendar_service():
    creds = None
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as f:
            creds = pickle.load(f)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0, access_type='offline', prompt='consent')
        with open('token.pickle', 'wb') as f:
            pickle.dump(creds, f)
    return build('calendar', 'v3', credentials=creds)


def fetch_events_on_date(service, date_str: str) -> list:
    """Fetch all events on a given date."""
    day_start = f"{date_str}T00:00:00Z"
    day_end   = f"{date_str}T23:59:59Z"
    result = service.events().list(
        calendarId='primary',
        timeMin=day_start,
        timeMax=day_end,
        singleEvents=True,
        orderBy='startTime'
    ).execute()

    events = []
    for e in result.get('items', []):
        start = e['start'].get('dateTime', '')
        end   = e['end'].get('dateTime', '')
        if start and end:
            events.append({
                "title":    e.get('summary', 'Untitled'),
                "start":    start[:16],
                "end":      end[:16],
                "location": e.get('location', '')
            })
    return events


def find_conflicts(existing: list, new_start: datetime, new_end: datetime) -> list:
    conflicts = []
    for ev in existing:
        s = datetime.fromisoformat(ev["start"])
        e = datetime.fromisoformat(ev["end"])
        if new_start < e and new_end > s:
            conflicts.append(ev)
    return conflicts


def parse_time_to_24h(time_str: str) -> str:
    """
    Convert various time formats to 24-hour format (HH:MM).
    Supports: "4 PM", "4PM", "4:30 PM", "4:30PM", "16:00", etc.
    Returns "HH:MM" or raises ValueError if format is invalid.
    """
    if not time_str or not isinstance(time_str, str):
        raise ValueError("Time must be a non-empty string")
    
    time_str = time_str.strip().upper()
    
    # Already in 24-hour format
    if re.match(r'^\d{1,2}:\d{2}$', time_str):
        hours, minutes = map(int, time_str.split(':'))
        if 0 <= hours <= 23 and 0 <= minutes <= 59:
            return f"{hours:02d}:{minutes:02d}"
        raise ValueError(f"Invalid 24-hour time: {time_str}")
    
    # Remove spaces for easier parsing
    time_str_no_space = time_str.replace(' ', '')
    
    # Parse 12-hour format with AM/PM
    match = re.match(r'^(\d{1,2})(?::(\d{2}))?(AM|PM)$', time_str_no_space)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2)) if match.group(2) else 0
        period = match.group(3)
        
        if hour < 1 or hour > 12 or minute < 0 or minute > 59:
            raise ValueError(f"Invalid 12-hour time: {time_str}")
        
        if period == 'PM' and hour != 12:
            hour += 12
        elif period == 'AM' and hour == 12:
            hour = 0
        
        return f"{hour:02d}:{minute:02d}"
    
    raise ValueError(f"Unable to parse time format: {time_str}. Use '4 PM', '4:30PM', or '16:00'")


def create_calendar_event(service, data: dict):
    """
    Create Google Calendar event with validation.
    Raises ValueError if required fields are missing or None.
    """
    # Validate required fields - check for None, empty string, or missing key
    if data.get('date') is None or data.get('date') == '':
        raise ValueError("Meeting date is required but not provided")
    if data.get('time') is None or data.get('time') == '':
        raise ValueError("Meeting time is required but not provided")
    if data.get('title') is None or data.get('title') == '':
        raise ValueError("Meeting title is required but not provided")
    
    # Ensure time is in HH:MM format
    time_str = data['time']
    if not re.match(r'^\d{2}:\d{2}$', str(time_str)):
        try:
            time_str = parse_time_to_24h(str(time_str))
        except ValueError as e:
            raise ValueError(f"Invalid time format: {e}")
    
    start_dt = datetime.fromisoformat(f"{data['date']}T{time_str}:00")

    duration = data.get("duration_minutes")

    # Default to 60 mins if missing/null
    if duration is None:
        duration = 60

    end_dt = start_dt + timedelta(minutes=int(duration))
    attendees = [{"email": em} for em in data.get("participants", [])]

    event = {
        'summary':  data['title'],
        'location': data.get('location', 'Google Meet'),
        'start':    {'dateTime': start_dt.isoformat(), 'timeZone': 'Asia/Kolkata'},
        'end':      {'dateTime': end_dt.isoformat(),   'timeZone': 'Asia/Kolkata'},
        'attendees': attendees,
        'conferenceData': {
            'createRequest': {
                'requestId': 'meet-' + start_dt.strftime("%Y%m%d%H%M"),
                'conferenceSolutionKey': {'type': 'hangoutsMeet'}
            }
        }
    }
    result = service.events().insert(
        calendarId='primary', body=event, conferenceDataVersion=1
    ).execute()
    return result


def call_gemini(prompt: str, max_retries: int = 3) -> str:
    """Call Gemini API with automatic retry logic for temporary errors."""
    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt
            )
            return response.text.strip()
        except ServerError as e:
            # 503 UNAVAILABLE - service temporarily unavailable
            if e.status_code == 503:
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt  # Exponential backoff: 1s, 2s, 4s
                    print(f"⏳ API temporarily unavailable. Retrying in {wait_time} seconds (attempt {attempt + 1}/{max_retries})...")
                    time.sleep(wait_time)
                    continue
                else:
                    raise Exception(
                        "❌ Gemini API is experiencing high demand. "
                        "Please try again in a few moments."
                    ) from e
            else:
                # For other server errors, raise immediately
                raise


def parse_json_response(text: str):
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return None


# STEP 1: EXTRACTION PROMPT 
# Extracts ALL fields from initial user message.

EXTRACTION_PROMPT = """
You are a meeting detail extractor. Your ONLY job is to parse structured data from user input.

Today's date : {today}
Today is     : {weekday}

Extract these fields:
  title             → string or null  (meeting purpose; null if not mentioned at all)
  date              → "YYYY-MM-DD" or null  (resolve relative dates using today above)
  time              → "HH:MM" 24-hour or null  (resolve "5 PM"→"17:00", "5:30PM"→"17:30", "11 AM"→"11:00")
  duration_minutes  → integer or null  ("45 mins"→45, "1 hour"→60, "2 hours"→120)
  participants      → list of email addresses only (e.g. ["a@b.com"]); [] if none
  location          → string or null

STRICT RULES — read carefully:
1. Return ONLY a raw JSON object. No markdown, no prose, no explanation.
2. Vague time words "evening", "morning", "afternoon", "night" with NO specific hour → time: null
3. "catch up", "sync", "meeting", "call", "set up" alone with no topic → title: null
4. Relative date resolution (today = {today}, {weekday}):
     "tomorrow"     → {today} + 1 day
     "next friday"  → the coming Friday (skip this week's Friday even if today is Friday)
     "this friday"  → Friday of the current week
     "10th May"     → nearest future May 10
     "next week"    → date: null (too vague, can't pick a specific day)
5. "evening" alone → time: null. "friday evening" → date resolved, time: null.
6. NEVER guess or fill in plausible values. Missing = null.

User message: "{user_input}"

Respond with ONLY this JSON (no other text):
{{
  "title": ...,
  "date": ...,
  "time": ...,
  "duration_minutes": ...,
  "participants": [...],
  "location": ...
}}
"""

def extract_from_input(user_input: str) -> dict:
    today_dt  = datetime.now()
    today_str = today_dt.strftime("%Y-%m-%d")
    weekday   = today_dt.strftime("%A")
    prompt = EXTRACTION_PROMPT.format(today=today_str, weekday=weekday, user_input=user_input)
    raw  = call_gemini(prompt)
    data = parse_json_response(raw)
    if data is None:
        raise ValueError(f"Extraction returned non-JSON: {raw}")
    return data


# ==================== STEP 1B: FORMAT CONFIRMED DETAILS ====================
# LLM formats the final confirmed details as clean JSON only

FORMAT_DETAILS_PROMPT = """
Format the following confirmed meeting details as a clean JSON object ONLY. No explanation, no markdown, no text before or after.

Title: {title}
Date: {date}
Time: {time}
Duration: {duration_minutes} minutes
Participants: {participants}
Location: {location}

Return ONLY the JSON object:
"""

def format_confirmed_details(data: dict) -> str:
    participants_str = ", ".join(data.get("participants", [])) if data.get("participants") else "None"
    prompt = FORMAT_DETAILS_PROMPT.format(
        title=data['title'],
        date=data['date'],
        time=data['time'],
        duration_minutes=data['duration_minutes'],
        participants=participants_str,
        location=data['location']
    )
    return call_gemini(prompt)


# ==================== STEP 2: ASK FOR MISSING FIELD ====================
# LLM phrases a natural, single follow-up question for the one missing field.

ASK_MISSING_PROMPT = """
You are a friendly scheduling assistant.

You are booking a meeting and you already know:
{known_summary}

You still need: {missing_field_label}

Ask the user for ONLY this one piece of information.
Be natural, concise, and friendly.
Do NOT ask for anything else. Do NOT mention other fields.
Output ONLY the question — no JSON, no preamble, nothing else.
"""

FIELD_LABELS = {
    "title": "the title or purpose of the meeting",
    "date":  "the date of the meeting",
    "time":  "the time of the meeting",
}

def ask_for_missing_field(field: str, known: dict) -> str:
    lines = []
    if known.get("title"):        lines.append(f"  Title: {known['title']}")
    if known.get("date"):         lines.append(f"  Date: {known['date']}")
    if known.get("time"):         lines.append(f"  Time: {known['time']}")
    if known.get("participants"): lines.append(f"  Participants: {', '.join(known['participants'])}")
    known_summary = "\n".join(lines) if lines else "  (nothing confirmed yet)"

    prompt = ASK_MISSING_PROMPT.format(
        known_summary=known_summary,
        missing_field_label=FIELD_LABELS.get(field, field)
    )
    return call_gemini(prompt)


# ==================== STEP 3: EXTRACT SINGLE FIELD FROM REPLY ====================
# After asking for one field, extract just that field from the user's reply.

SINGLE_FIELD_PROMPT = """
You are a meeting detail extractor.

The assistant just asked the user for: "{field_label}"
The user replied: "{user_reply}"
Today's date: {today} ({weekday})

Extract ONLY the value for "{field_name}" from the user's reply.
Apply same date/time parsing rules (relative dates, 12h→24h conversion, etc.)

Return ONLY a raw JSON with ONE key:
  {{"field_name": extracted_value_or_null}}

Replace "field_name" with the actual field name below.
Field name to use as the JSON key: {field_name}

If you cannot extract a clear value, return: {{"{field_name}": null}}

No markdown. No explanation. Only JSON.
"""

def extract_single_field(field: str, user_reply: str) -> dict:
    today_dt  = datetime.now()
    today_str = today_dt.strftime("%Y-%m-%d")
    weekday   = today_dt.strftime("%A")
    prompt = SINGLE_FIELD_PROMPT.format(
        field_label=FIELD_LABELS.get(field, field),
        field_name=field,
        user_reply=user_reply,
        today=today_str,
        weekday=weekday
    )
    raw    = call_gemini(prompt)
    result = parse_json_response(raw)
    return result if result else {}


# ==================== STEP 3B: GENERATE CONVERSATIONAL SUCCESS MESSAGE ====================

SUCCESS_MESSAGE_PROMPT = """
You are a friendly scheduling assistant. The user has successfully scheduled a meeting.

Generate a warm, conversational congratulatory message with meeting details.

Meeting Details:
- Title: {title}
- Date: {date}
- Time: {time}
- Duration: {duration_minutes} minutes
- Location: {location}
- Participants: {participants}

Create a friendly message that:
1. Congratulates them
2. Briefly summarizes the meeting details
3. Mentions they can join from Google Meet
4. Offers to help with anything else
5. Uses emojis naturally

Keep it concise (2-3 sentences max). Be warm and professional.
Output ONLY the message text, no JSON, no markdown headers.
"""

def generate_success_message(data: dict) -> str:
    """Generate LLM-based conversational success message"""
    participants_str = ", ".join(data.get("participants", [])) if data.get("participants") else "You (solo)"
    
    prompt = SUCCESS_MESSAGE_PROMPT.format(
        title=data.get("title", "Untitled"),
        date=data.get("date", "TBD"),
        time=data.get("time", "TBD"),
        duration_minutes=data.get("duration_minutes", 60),
        location=data.get("location", "Google Meet"),
        participants=participants_str
    )
    return call_gemini(prompt)


# ==================== STEP 4: CONFLICT HANDLING ====================

CONFLICT_WARN_PROMPT = """
You are a scheduling assistant. The user wants to book a meeting that conflicts with an existing one.

New meeting:
  Title    : {title}
  Date     : {date}
  Time     : {time}
  Duration : {duration} minutes

Conflicting event(s) already on the calendar (JSON details will be shown separately):
{conflict_summary}

Write a short, friendly warning message to the user. Tell them:
1. There is a conflict.
2. Briefly mention the conflicting meeting name and time.
3. Ask: "Would you still like to schedule this meeting, or would you prefer a different time?"

Output ONLY the message text — no JSON.
"""

CONFLICT_DECISION_PROMPT = """
You are a scheduling assistant resolving a meeting conflict.

New meeting: "{title}" on {date} at {time} for {duration} minutes.
User replied to conflict warning: "{user_reply}"

Determine the user's intent and return ONLY raw JSON (no markdown, no extra text):

User wants to book anyway / proceed / yes:
  {{"decision": "proceed"}}

User wants a different time AND gave a specific new time/date:
  {{"decision": "reschedule", "date": "YYYY-MM-DD", "time": "HH:MM"}}

User wants a different time but did NOT specify when:
  {{"decision": "ask_new_time"}}

User wants to cancel / no / don't book:
  {{"decision": "cancel"}}
"""
DAILY_SUMMARY_PROMPT = """
You are an AI Meeting Assistant.

Summarize today's meetings as briefly as possible.

The user's meeting list is below:
{meetings}

Output a short summary with these sections:
- Overall focus
- Top priorities
- One quick preparation tip

Keep the summary to a maximum of 5 sentences and under 90 words.
Use simple, direct language. Do not add extra sections or lengthy prose.
"""

def generate_daily_schedule_summary(meetings):

    formatted_meetings = ""

    for index, meeting in enumerate(meetings, start=1):
        title, time, participants, location, event_link = meeting
        location_text = location or "Google Meet"
        event_link_text = event_link or "No link available"

        formatted_meetings += f"{index}. {title} at {time} on {location_text}. Link: {event_link_text}\n"

    prompt = DAILY_SUMMARY_PROMPT.format(
        meetings=formatted_meetings
    )

    ai_summary = call_gemini(prompt)

    full_output = (
        "📅 Today's Meetings\n\n"
        + formatted_meetings
        + "\n📝 AI Daily Summary\n\n"
        + ai_summary
    )

    return full_output


def generate_natural_response_for_meetings(meetings, user_query: str = None, action: str = "show_meetings") -> str:
    """Ask the LLM to produce a short, natural-language response about meetings.

    - `meetings` is a list of dict-like items. The function will format them safely.
    - `user_query` is optional context (what the user asked).
    - `action` controls whether the response should simply show meetings or summarize them.
    Returns a short assistant-style string.
    """
    formatted = ""
    for m in meetings:
        title = m.get("title") or m.get("summary") or "Untitled"
        time = m.get("time") or (m.get("start") or "")
        location = m.get("location", "")
        link = m.get("event_link") or m.get("htmlLink") or m.get("event_link") or m.get("link", "")
        formatted += f"- {title} | {time} | {location} | {link}\n"

    user_line = f"User asked: {user_query}\n\n" if user_query else ""

    if action == "summarize_meetings":
        prompt = (
            "You are a concise AI assistant. The user asked for a meeting summary.\n"
            + user_line
            + "Here are the relevant meetings (one per line):\n"
            + formatted
            + "\nGenerate a concise summary of the upcoming meetings. Keep it brief and clear."
        )
    else:
        prompt = (
            "You are a concise AI assistant. Reply in 1-3 short sentences (max 60 words).\n"
            + user_line
            + "Here are the relevant meetings (one per line):\n"
            + formatted
            + "\nAnswer clearly."
        )

    resp = call_gemini(prompt)
    return resp.strip()

def handle_conflict(data: dict, conflicts: list):
    # Build a brief summary for the LLM prompt
    conflict_summary = "\n".join(
        f"  - '{c['title']}' from {c['start'][11:]} to {c['end'][11:]}" for c in conflicts
    )

    # LLM generates natural warning text
    warn_msg = call_gemini(CONFLICT_WARN_PROMPT.format(
        title=data["title"], date=data["date"], time=data["time"],
        duration=data["duration_minutes"], conflict_summary=conflict_summary
    ))
    print(f"\n🤖 Assistant: {warn_msg}")

    # Always show raw conflict JSON as required
    print(f"\n⚠️  Conflicting event(s) — full details:")
    print(json.dumps(conflicts, indent=2))
    print()

    while True:
        user_reply = input("You: ").strip()
        if not user_reply:
            print("🤖 Assistant: No input received. Cancelling to be safe.")
            return None

        raw      = call_gemini(CONFLICT_DECISION_PROMPT.format(
            title=data["title"], date=data["date"], time=data["time"],
            duration=data["duration_minutes"], user_reply=user_reply
        ))
        decision = parse_json_response(raw)

        if decision is None:
            print("🤖 Assistant: I didn't understand that. Please say: proceed, reschedule, or cancel.")
            continue

        action = decision.get("decision")

        if action == "proceed":
            print("🤖 Assistant: Got it! Booking the meeting as planned.")
            return data

        elif action == "reschedule":
            data["date"] = decision.get("date", data["date"])
            data["time"] = decision.get("time", data["time"])
            print(f"🤖 Assistant: Rescheduled to {data['date']} at {data['time']}. Booking now!")
            return data

        elif action == "ask_new_time":
            print("🤖 Assistant: Sure! What date and time works better for you?")
            new_input = input("You: ").strip()
            if not new_input:
                print("🤖 Assistant: No input. Cancelling.")
                return None
            extracted = extract_from_input(new_input)
            if extracted.get("date"): data["date"] = extracted["date"]
            if extracted.get("time"): data["time"] = extracted["time"]
            print(f"🤖 Assistant: Got it — rescheduled to {data['date']} at {data['time']}. Booking now!")
            return data

        elif action == "cancel":
            print("🤖 Assistant: No problem! Meeting not scheduled. Have a great day!")
            return None

        else:
            print("🤖 Assistant: Could you clarify — proceed with the booking, pick a new time, or cancel?")


# MAIN 

REQUIRED_FIELDS = ["title", "date", "time"]

def fill_missing_fields(data: dict):
    """
    For each required field that is null/missing, ask the user via a
    LLM-generated question, extract their answer, and merge.
    Loops until the field is filled or user quits.
    """
    for field in REQUIRED_FIELDS:
        while not data.get(field):
            question = ask_for_missing_field(field, data)
            print(f"🤖 Assistant: {question}")

            user_reply = input("You: ").strip()
            if not user_reply:
                print("🤖 Assistant: No input received. Exiting.")
                return None

            extracted = extract_single_field(field, user_reply)
            value = extracted.get(field)

            if value:
                data[field] = value
            else:
                print("🤖 Assistant: Hmm, I couldn't catch that. Let me ask again.")

    # Apply defaults for optional fields
    data["duration_minutes"] = int(data.get("duration_minutes") or 60)
    data["location"]         = data.get("location") or "Google Meet"
    data["participants"]     = data.get("participants") or []
    return data


def run_bot():
    print("\n📅 Meeting Scheduler Bot")
    print("=" * 45)
    print("🤖 Assistant: Hi! Tell me about the meeting you'd like to schedule.")

    user_input = input("You: ").strip()
    if not user_input:
        print("🤖 Assistant: No input received. Goodbye!")
        return

    # Step 1 — Extract whatever is possible from initial input
    try:
        data = extract_from_input(user_input)
    except Exception as e:
        print(f"🤖 Assistant: Something went wrong parsing your input: {e}")
        return

    # Step 2 — Ask for any missing required fields one by one
    data = fill_missing_fields(data)
    if data is None:
        return

    # Confirmed summary
    print(f"\n✅ Meeting details confirmed:")
    confirmation_output = format_confirmed_details(data)
    print(confirmation_output)

    # Step 3 — Google Calendar auth
    print("\n🔐 Connecting to Google Calendar...")
    service = get_calendar_service()

    # Step 4 — Conflict check
    new_start = datetime.fromisoformat(f"{data['date']}T{data['time']}:00")
    new_end   = new_start + timedelta(minutes=data["duration_minutes"])
    existing  = fetch_events_on_date(service, data["date"])
    conflicts = find_conflicts(existing, new_start, new_end)

    if conflicts:
        data = handle_conflict(data, conflicts)
        if data is None:
            return

    # Step 5 — Create event
    print("\n📆 Creating your calendar event...")
    link = create_calendar_event(service, data)
    save_meeting(data, link)
    print(f"\n🎉 Meeting scheduled successfully!")
    print(f"   🔗 {link}")


if __name__ == "__main__":
    create_table()
    run_bot()
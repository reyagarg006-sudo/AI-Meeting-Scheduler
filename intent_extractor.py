from datetime import datetime
from typing import Dict, Any
from main import call_gemini, parse_json_response


INTENT_PROMPT = """
You are a meeting assistant.

Today's date: {today}

Convert the user's natural language into a small JSON describing what the user wants.

Allowed intents:
- create_meeting
- get_upcoming_meetings
- check_availability
- get_todays_meetings
- show_meetings
- summarize_meetings

Notes: When the user asks about their calendar ("What meetings do I have...", "Show my meetings", "List my upcoming meetings"), prefer the `show_meetings` intent. When the user asks to "Schedule" or "Set up" a meeting, use `create_meeting`.

Return ONLY a JSON object with the shape:
{{
  "intent": "<one of the allowed intents>",
  "start_date": "YYYY-MM-DD or null",
  "end_date": "YYYY-MM-DD or null",
  "parameters": {{ ... }}
}}

For show_meetings and summarize_meetings, fill only start_date/end_date and leave parameters empty.
For get_upcoming_meetings, return amount and unit, for example:
{{"intent": "get_upcoming_meetings", "start_date": null, "end_date": null, "parameters": {{"amount": 5, "unit": "minutes"}}}}

Examples:
User: "Show meetings for next 3 days"
-> {{"intent": "show_meetings", "start_date": "2026-06-02", "end_date": "2026-06-05", "parameters": {{}}}}

User: "Summarize my meetings this week"
-> {{"intent": "summarize_meetings", "start_date": "2026-06-02", "end_date": "2026-06-08", "parameters": {{}}}}

User: "Am I free tomorrow from 2 PM to 4 PM?"
-> {{"intent": "check_availability", "start_date": null, "end_date": null, "parameters": {{"start": "tomorrow 2 PM", "end": "tomorrow 4 PM"}}}}

User: "Schedule project review tomorrow at 3 PM"
-> {{"intent": "create_meeting", "start_date": null, "end_date": null, "parameters": {{"title": "Project Review", "date": "tomorrow", "time": "3 PM"}}}}

User: "What meetings do I have tomorrow?"
-> {{"intent": "show_meetings", "start_date": "2026-06-04", "end_date": "2026-06-04", "parameters": {{}}}}

User: "Show my meetings this week"
-> {{"intent": "show_meetings", "start_date": "2026-06-02", "end_date": "2026-06-08", "parameters": {{}}}}

If you cannot determine an intent, return {{"intent": "unknown", "start_date": null, "end_date": null, "parameters": {{}}}}
"""


def extract_intent(user_input: str) -> Dict[str, Any]:
    today = datetime.now().strftime("%Y-%m-%d")
    prompt = INTENT_PROMPT.format(today=today) + f"\nUser: \"{user_input}\"\n\nRespond with JSON:"
    raw = call_gemini(prompt)
    # Debug: print raw model output for diagnosis
    print("[intent_extractor] Raw model response:", raw)
    data = parse_json_response(raw)
    # Debug: print parsed JSON intent
    print("[intent_extractor] Parsed intent:", data)
    if not data or not isinstance(data, dict):
        return {"intent": "unknown", "start_date": None, "end_date": None, "parameters": {}}
    return data

import streamlit as st
from calendar_sync import sync_google_calendar
from database import get_todays_meetings, create_table
from email_service import send_daily_summary_email, EMAIL_ADDRESS
from main import (
    extract_from_input,
    get_calendar_service,
    create_calendar_event,
    generate_success_message,
    ask_for_missing_field,
    extract_single_field,
    generate_daily_schedule_summary,
    generate_natural_response_for_meetings,
)
from database import save_meeting

# Initialize database tables
create_table()

#  HELPERS

def _field_tag(field: str) -> str:
    return {"title": "Meeting Title", "date": "Date", "time": "Time"}.get(field, field.title())


def _progress_html(data: dict) -> str:
    """Render a live meeting-detail tracker card as HTML."""
    fields = [
        ("📌", "Title",    data.get("title")),
        ("📅", "Date",     data.get("date")),
        ("⏰", "Time",     data.get("time")),
        ("⏱",  "Duration", f"{data.get('duration_minutes', 60)} min" if data.get("duration_minutes") else None),
        ("📍", "Location", data.get("location")),
        ("👥", "Guests",   ", ".join(data["participants"]) if data.get("participants") else None),
    ]
    rows = ""
    for icon, label, value in fields:
        if value and str(value) not in ("None", ""):
            rows += f"""
            <div class="pi-row filled">
              <span class="pi-icon">{icon}</span>
              <span class="pi-label">{label}</span>
              <span class="pi-value">{value}</span>
            </div>"""
        else:
            rows += f"""
            <div class="pi-row empty">
              <span class="pi-icon">{icon}</span>
              <span class="pi-label">{label}</span>
              <span class="pi-value pi-missing">—</span>
            </div>"""
    return f'<div class="progress-info">{rows}</div>'

#  PAGE CONFIG


st.set_page_config(
    page_title="Schedulr · AI Meeting Assistant",
    page_icon="🗓",
    layout="centered",
)

#  GLOBAL CSS


st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,300;12..96,400;12..96,500;12..96,600;12..96,700;12..96,800&family=JetBrains+Mono:wght@400;500&display=swap');

/* ═══════════ TOKENS ═══════════ */
:root {
    --bg:          #080a10;
    --bg2:         #0c0e16;
    --surface:     #10131c;
    --surface2:    #141720;
    --border:      #1a1f2e;
    --border2:     #222840;
    --accent:      #4f7cff;
    --accent-glow: rgba(79,124,255,.18);
    --accent2:     #9b6dff;
    --accent3:     #00d4aa;
    --danger:      #ff5c5c;
    --text-1:      #eceef5;
    --text-2:      #7b82a0;
    --text-3:      #3a3f55;
    --font:        'Bricolage Grotesque', sans-serif;
    --mono:        'JetBrains Mono', monospace;
    --r:           16px;
    --r-sm:        10px;
}

/* ═══════════ BASE ═══════════ */
*, *::before, *::after { box-sizing: border-box; }

html, body,
[data-testid="stAppViewContainer"],
[data-testid="stApp"] {
    background: var(--bg) !important;
    font-family: var(--font) !important;
    color: var(--text-1) !important;
}

[data-testid="stHeader"],
[data-testid="stToolbar"] { display: none !important; }
[data-testid="stSidebar"]  { display: none !important; }
#MainMenu, footer          { display: none !important; }

[data-testid="stAppViewContainer"] > .main > .block-container {
    max-width: 780px;
    padding: 0 1.25rem 7rem;
    margin: 0 auto;
}

/* ambient top glow */
[data-testid="stAppViewContainer"]::before {
    content: '';
    position: fixed;
    top: -100px; left: 50%;
    transform: translateX(-50%);
    width: 660px; height: 300px;
    background: radial-gradient(ellipse, rgba(79,124,255,.07) 0%, transparent 70%);
    pointer-events: none;
    z-index: 0;
}

/* ═══════════ STICKY HEADER ═══════════ */
.app-header {
    position: sticky; top: 0; z-index: 100;
    background: rgba(8,10,16,.88);
    backdrop-filter: blur(20px);
    -webkit-backdrop-filter: blur(20px);
    border-bottom: 1px solid var(--border);
    padding: 1rem 0 0.9rem;
    margin-bottom: 1.8rem;
}
.app-header-inner {
    display: flex; align-items: center; gap: 0.7rem;
}
.app-logo {
    width: 34px; height: 34px;
    background: linear-gradient(135deg, var(--accent), var(--accent2));
    border-radius: 9px;
    display: flex; align-items: center; justify-content: center;
    font-size: 1rem;
    box-shadow: 0 0 16px var(--accent-glow);
    flex-shrink: 0;
}
.app-title {
    font-size: 1.1rem; font-weight: 700; letter-spacing: -0.02em;
    background: linear-gradient(90deg, var(--text-1) 55%, var(--text-2));
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text;
}
.app-badge {
    margin-left: auto;
    background: rgba(0,212,170,.1);
    border: 1px solid rgba(0,212,170,.2);
    color: var(--accent3);
    font-family: var(--mono); font-size: 0.6rem; font-weight: 500;
    letter-spacing: 0.08em; text-transform: uppercase;
    padding: 0.2rem 0.55rem; border-radius: 20px;
}

/* ═══════════ WELCOME SCREEN ═══════════ */
.welcome-wrap { animation: fadeUp 0.4s ease both; padding: 0.5rem 0; }

.welcome-hero { text-align: center; padding: 2rem 1rem 1.5rem; }

.hero-icon {
    font-size: 2.8rem; display: block; margin-bottom: 0.9rem;
    animation: float 3s ease-in-out infinite;
}
@keyframes float {
    0%,100% { transform: translateY(0); }
    50%     { transform: translateY(-7px); }
}

.welcome-hero h2 {
    font-size: 1.75rem; font-weight: 800; letter-spacing: -0.04em;
    background: linear-gradient(135deg, var(--text-1) 25%, var(--accent) 65%, var(--accent2));
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text;
    margin: 0 0 0.55rem; line-height: 1.2;
}
.welcome-hero p {
    color: var(--text-2); font-size: 0.9rem; line-height: 1.65;
    max-width: 400px; margin: 0 auto 1.6rem;
}

.example-grid {
    display: grid; grid-template-columns: 1fr 1fr;
    gap: 0.55rem; max-width: 520px; margin: 0 auto;
}
.example-chip {
    background: var(--surface); border: 1px solid var(--border2);
    border-radius: var(--r-sm); padding: 0.6rem 0.8rem; text-align: left;
    transition: border-color .18s, background .18s, transform .15s;
}
.example-chip:hover {
    border-color: var(--accent); background: rgba(79,124,255,.06);
    transform: translateY(-2px);
}
.ec-label {
    font-size: 0.68rem; font-weight: 600; color: var(--accent);
    letter-spacing: 0.06em; text-transform: uppercase;
    margin-bottom: 0.2rem; font-family: var(--mono);
}
.ec-text { font-size: 0.79rem; color: var(--text-2); line-height: 1.4; }

.features-row {
    display: flex; gap: 0.45rem; justify-content: center;
    flex-wrap: wrap; margin-top: 1.4rem;
}
.feat-pill {
    background: var(--surface2); border: 1px solid var(--border);
    border-radius: 20px; font-size: 0.73rem; color: var(--text-2);
    padding: 0.26rem 0.7rem; display: flex; align-items: center; gap: 0.28rem;
}

/* ═══════════ CHAT MESSAGES ═══════════ */
[data-testid="stChatMessage"] {
    background: var(--surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--r) !important;
    padding: 1rem 1.2rem !important;
    margin-bottom: 0.5rem !important;
    animation: fadeUp 0.22s cubic-bezier(.2,.8,.4,1) both;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    background: #0e1525 !important;
    border-color: #182040 !important;
}
@keyframes fadeUp {
    from { opacity:0; transform: translateY(8px) scale(.99); }
    to   { opacity:1; transform: translateY(0)   scale(1);   }
}
[data-testid="stChatMessageAvatarAssistant"],
[data-testid="stChatMessageAvatarUser"] {
    border-radius: 50% !important;
    border: 1.5px solid var(--border2) !important;
    background: var(--bg2) !important;
}
[data-testid="stMarkdownContainer"] p {
    font-family: var(--font) !important;
    color: var(--text-1) !important;
    font-size: 0.92rem !important;
    line-height: 1.7 !important;
}
[data-testid="stMarkdownContainer"] strong { color:#fff !important; font-weight:600 !important; }
[data-testid="stMarkdownContainer"] a      { color: var(--accent) !important; }
[data-testid="stMarkdownContainer"] hr     { border-color: var(--border) !important; margin:.75rem 0 !important; }

/* markdown table */
[data-testid="stMarkdownContainer"] table {
    width: 100%; border-collapse: collapse;
    font-size: 0.83rem; margin: 0.4rem 0;
}
[data-testid="stMarkdownContainer"] td {
    padding: 0.35rem 0.6rem;
    border-bottom: 1px solid var(--border);
    color: var(--text-2);
}
[data-testid="stMarkdownContainer"] td:first-child { color: var(--text-3); width: 28px; }
[data-testid="stMarkdownContainer"] td code {
    background: var(--bg2); border: 1px solid var(--border2);
    border-radius: 4px; padding: 0.1rem 0.4rem;
    font-family: var(--mono); font-size: 0.78rem; color: var(--text-1);
}
[data-testid="stMarkdownContainer"] th { display: none; }

/* ═══════════ FIELD TAG ═══════════ */
.field-tag {
    display: inline-flex; align-items: center; gap: 0.3rem;
    background: rgba(79,124,255,.1); color: var(--accent);
    border: 1px solid rgba(79,124,255,.22);
    border-radius: 20px; font-family: var(--mono);
    font-size: 0.63rem; font-weight: 500;
    letter-spacing: 0.07em; text-transform: uppercase;
    padding: 0.17rem 0.58rem 0.17rem 0.48rem;
    margin-bottom: 0.5rem;
}
.field-tag::before {
    content: ''; width: 5px; height: 5px;
    background: var(--accent); border-radius: 50%; display: inline-block;
}

/* ═══════════ PROGRESS INFO ═══════════ */
.progress-info {
    background: var(--surface2); border: 1px solid var(--border2);
    border-radius: var(--r-sm); padding: 0.15rem 0;
    margin: 0.5rem 0 0.1rem; overflow: hidden;
}
.pi-row {
    display: flex; align-items: center; gap: 0.55rem;
    padding: 0.38rem 0.85rem;
    border-bottom: 1px solid var(--border);
    transition: background .15s;
}
.pi-row:last-child { border-bottom: none; }
.pi-row.filled:hover { background: rgba(255,255,255,.02); }
.pi-icon  { font-size: 0.82rem; width: 1rem; text-align: center; flex-shrink: 0; }
.pi-label { color: var(--text-2); min-width: 58px; font-size: 0.76rem; }
.pi-value { color: var(--text-1); font-family: var(--mono); font-size: 0.76rem; }
.pi-missing { color: var(--text-3) !important; }

/* ═══════════ SUCCESS CARD ═══════════ */
.success-card {
    background: linear-gradient(135deg, rgba(0,212,170,.06), rgba(79,124,255,.05));
    border: 1px solid rgba(0,212,170,.2);
    border-radius: var(--r); padding: 1.3rem 1.4rem; margin-bottom: 0.6rem;
    animation: successPop .35s cubic-bezier(.2,.8,.4,1) both;
}
@keyframes successPop {
    from { opacity:0; transform: scale(.97); }
    to   { opacity:1; transform: scale(1);   }
}
.sc-header {
    display: flex; align-items: center; gap: 0.6rem; margin-bottom: 0.8rem;
}
.sc-icon {
    width: 32px; height: 32px;
    background: linear-gradient(135deg, var(--accent3), var(--accent));
    border-radius: 8px;
    display: flex; align-items: center; justify-content: center;
    font-size: 0.95rem;
    box-shadow: 0 0 14px rgba(0,212,170,.22);
    flex-shrink: 0;
}
.sc-title   { font-weight: 700; font-size: 0.97rem; color: var(--text-1); }
.sc-subtitle { font-size: 0.72rem; color: var(--accent3); font-family: var(--mono); }
.sc-msg {
    color: var(--text-2) !important; font-size: 0.86rem !important;
    line-height: 1.65 !important; margin: 0 !important;
}

/* ═══════════ CHAT INPUT ═══════════ */
[data-testid="stBottom"] { background: transparent !important; }

[data-testid="stChatInputContainer"] {
    background: var(--surface) !important;
    border: 1px solid var(--border2) !important;
    border-radius: var(--r) !important;
    padding: 0.12rem 0.55rem !important;
    box-shadow: 0 16px 40px rgba(0,0,0,.5), inset 0 1px 0 rgba(255,255,255,.03) !important;
    transition: border-color .2s, box-shadow .2s !important;
}
[data-testid="stChatInputContainer"]:focus-within {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px var(--accent-glow), 0 16px 40px rgba(0,0,0,.5) !important;
}
[data-testid="stChatInputContainer"] textarea {
    background: transparent !important; color: var(--text-1) !important;
    font-family: var(--font) !important; font-size: 0.92rem !important;
    caret-color: var(--accent) !important;
}
[data-testid="stChatInputContainer"] textarea::placeholder {
    color: var(--text-3) !important; font-style: italic;
}
[data-testid="stChatInputSubmitButton"] button {
    background: linear-gradient(135deg, var(--accent), var(--accent2)) !important;
    border: none !important; border-radius: var(--r-sm) !important;
    color: #fff !important; width:32px !important; height:32px !important;
    box-shadow: 0 0 12px var(--accent-glow) !important;
    transition: opacity .15s, transform .15s !important;
}
[data-testid="stChatInputSubmitButton"] button:hover {
    opacity:.88 !important; transform: scale(1.06) !important;
}

/* ═══════════ LINK BUTTON ═══════════ */
[data-testid="stLinkButton"] a {
    background: linear-gradient(135deg, var(--accent), var(--accent2)) !important;
    color: #fff !important; border: none !important;
    border-radius: var(--r-sm) !important;
    font-family: var(--font) !important; font-weight: 600 !important;
    font-size: 0.82rem !important; padding: 0.48rem 1.05rem !important;
    text-decoration: none !important; display: inline-flex !important;
    align-items: center !important; gap: 0.3rem !important;
    margin-top: 0.25rem !important;
    box-shadow: 0 4px 14px var(--accent-glow) !important;
    transition: opacity .15s, transform .15s, box-shadow .15s !important;
}
[data-testid="stLinkButton"] a:hover {
    opacity:.9 !important; transform: translateY(-1px) !important;
    box-shadow: 0 6px 22px var(--accent-glow) !important;
}

/* ═══════════ SPINNER ═══════════ */
[data-testid="stSpinner"] p {
    color: var(--text-2) !important; font-size: 0.78rem !important;
    font-family: var(--mono) !important;
}

/* ═══════════ ERROR ═══════════ */
[data-testid="stAlert"] {
    background: rgba(255,92,92,.06) !important;
    border: 1px solid rgba(255,92,92,.2) !important;
    border-radius: var(--r-sm) !important; color: var(--danger) !important;
}

/* ═══════════ SCROLLBAR ═══════════ */
::-webkit-scrollbar              { width: 4px; }
::-webkit-scrollbar-track        { background: transparent; }
::-webkit-scrollbar-thumb        { background: var(--border2); border-radius: 4px; }
::-webkit-scrollbar-thumb:hover  { background: var(--text-3); }
</style>
""", unsafe_allow_html=True)



#  SESSION STATE

if "messages"       not in st.session_state: st.session_state.messages       = []
if "meeting_data"   not in st.session_state: st.session_state.meeting_data   = {}
if "awaiting_field" not in st.session_state: st.session_state.awaiting_field = None

#  STICKY HEADER


st.markdown("""
<div class="app-header">
  <div class="app-header-inner">
    <div class="app-logo">🗓</div>
    <span class="app-title">Schedulr</span>
    <span class="app-badge">✦ AI-powered</span>
  </div>
</div>
""", unsafe_allow_html=True)

# DAILY AI SUMMARY BUTTON

if st.button("📋 Generate Today's Schedule Summary"):

    with st.spinner("Syncing calendar before summary..."):
        sync_google_calendar()

    meetings = get_todays_meetings()

    if meetings:

        with st.spinner("Analyzing today's schedule..."):

            summary = generate_daily_schedule_summary(
                meetings
            )

        st.markdown("## 📅 Today's Schedule Summary")
        st.markdown(summary)

        if send_daily_summary_email(EMAIL_ADDRESS, summary):
            st.success("✅ Daily summary emailed to scheduler.")
        else:
            st.warning("Summary generated, but email was not sent. Check email settings.")

    else:

        st.info(
            "No meetings scheduled for today."
        )

#  REQUIRED FIELDS

REQUIRED_FIELDS = ["title", "date", "time"]

#  WELCOME SCREEN
if not st.session_state.messages:
    st.markdown("""
    <div class="welcome-wrap">
      <div class="welcome-hero">
        <span class="hero-icon">🗓</span>
        <h2>Schedule meetings in seconds</h2>
        <p>Describe your meeting in plain English. I'll pull out the details, ask for anything missing, and create your Google Calendar event instantly.</p>
        <div class="example-grid">
          <div class="example-chip">
            <div class="ec-label">Quick sync</div>
            <div class="ec-text">Team standup tomorrow at 10 AM</div>
          </div>
          <div class="example-chip">
            <div class="ec-label">1-on-1</div>
            <div class="ec-text">Catch up with Priya on Friday at 3 PM for 30 mins</div>
          </div>
          <div class="example-chip">
            <div class="ec-label">With guests</div>
            <div class="ec-text">Product review next Monday 2 PM with alice@co.com</div>
          </div>
          <div class="example-chip">
            <div class="ec-label">Offsite</div>
            <div class="ec-text">Client lunch May 20 at 1 PM at The Taj</div>
          </div>
        </div>
        <div class="features-row">
          <div class="feat-pill">⚡ Instant extraction</div>
          <div class="feat-pill">🔗 Google Calendar</div>
          <div class="feat-pill">🤖 Smart follow-ups</div>
          <div class="feat-pill">📧 Guest invites</div>
        </div>
      </div>
    </div>
    """, unsafe_allow_html=True)

#  CHAT HISTORY
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg.get("field_tag"):
            st.markdown(
                f'<div class="field-tag">Needs · {msg["field_tag"]}</div>',
                unsafe_allow_html=True,
            )
        if msg.get("success_html"):
            st.markdown(msg["success_html"], unsafe_allow_html=True)
        st.markdown(msg["content"])
        if msg.get("progress_data"):
            st.markdown(_progress_html(msg["progress_data"]), unsafe_allow_html=True)


#  CHAT INPUT
user_input = st.chat_input("Describe your meeting… e.g. 'Standup tomorrow at 10 AM'")

if user_input:

    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    try:

        # Attempt intent extraction and tool routing (Gemini decides intent)
        try:
            from intent_extractor import extract_intent
            import calendar_tools as ct
            intent = extract_intent(user_input)
        except Exception:
            intent = {"intent": "unknown", "parameters": {}}

        print("INTENT DEBUG:", intent)
        intent_name = intent.get("intent", "unknown")
        params = intent.get("parameters", {}) or {}

        # Handle: show or summarize meetings by date range
        if intent_name in ("show_meetings", "summarize_meetings"):
            start_date = intent.get("start_date")
            end_date = intent.get("end_date")
            if not start_date or not end_date:
                response = "I couldn't determine the date range from your request. Please ask again with a clear timeframe."
            else:
                with st.spinner("Fetching meetings from Google Calendar..."):
                    meetings = ct.get_calendar_events(start_date, end_date)

                if not meetings:
                    response = f"No meetings found between {start_date} and {end_date}."
                else:
                    response = generate_natural_response_for_meetings(meetings, user_input, action=intent_name)

            st.session_state.messages.append({"role": "assistant", "content": response})
            with st.chat_message("assistant"):
                st.markdown(response)
            st.stop()

        # Handle: get_meetings_next_hours / get_upcoming_meetings
        if intent_name in ("get_meetings_next_hours", "get_upcoming_meetings"):
            amount = params.get("amount")
            unit = params.get("unit")
            hours = None
            if amount is not None and unit is not None:
                try:
                    amount_value = float(amount)
                    unit_text = str(unit).strip().lower()
                    if unit_text.startswith("min"):
                        hours = amount_value / 60.0
                    elif unit_text.startswith("hour"):
                        hours = amount_value
                    elif unit_text.startswith("day"):
                        hours = amount_value * 24.0
                except Exception:
                    hours = None
            if hours is None:
                try:
                    hours = float(params.get("hours", 1))
                except Exception:
                    hours = 1.0
            if hours <= 0:
                hours = 1.0

            with st.spinner(f"Fetching meetings in next {hours:.2f} hours..."):
                meetings = ct.get_meetings_next_hours(hours=hours, sync=True)

            if not meetings:
                if amount is not None and unit is not None:
                    unit_text = str(unit).strip().lower()
                    if unit_text.startswith("min"):
                        response = f"No meetings scheduled in the next {amount} minutes."
                    elif unit_text.startswith("hour"):
                        response = f"No meetings scheduled in the next {amount} hours."
                    elif unit_text.startswith("day"):
                        response = f"No meetings scheduled in the next {amount} days."
                    else:
                        response = f"No meetings scheduled in the next {amount} {unit_text}."
                else:
                    response = f"No meetings scheduled in the next {hours:.2f} hours."
            else:
                response = generate_natural_response_for_meetings(meetings, user_input)

            st.session_state.messages.append({"role": "assistant", "content": response})
            with st.chat_message("assistant"):
                st.markdown(response)
            st.stop()

        # Handle: check_availability
        if intent_name == "check_availability":
            start_raw = params.get("start")
            end_raw = params.get("end")
            if not start_raw or not end_raw:
                response = "Please provide the time range, e.g. 'tomorrow 2 PM to 4 PM'."
                st.session_state.messages.append({"role": "assistant", "content": response})
                with st.chat_message("assistant"):
                    st.markdown(response)
                st.stop()

            # Try to parse natural phrases using existing extractor
            start_parsed = extract_from_input(start_raw)
            end_parsed = extract_from_input(end_raw)

            if not start_parsed.get("date") or not start_parsed.get("time") or not end_parsed.get("date") or not end_parsed.get("time"):
                response = "I couldn't parse the times. Please provide explicit dates and times."
                st.session_state.messages.append({"role": "assistant", "content": response})
                with st.chat_message("assistant"):
                    st.markdown(response)
                st.stop()

            start_iso = f"{start_parsed['date']}T{start_parsed['time']}:00"
            end_iso = f"{end_parsed['date']}T{end_parsed['time']}:00"

            avail = ct.check_availability(start_iso, end_iso)
            if avail.get("available"):
                response = f"You're free from {start_parsed['date']} {start_parsed['time']} to {end_parsed['time']}."
            else:
                # Let LLM craft a short explanation of conflicts
                conflicts = avail.get("conflicts", [])
                response = generate_natural_response_for_meetings(conflicts, user_input)

            st.session_state.messages.append({"role": "assistant", "content": response})
            with st.chat_message("assistant"):
                st.markdown(response)
            st.stop()

        # Handle: get_todays_meetings
        if intent_name == "get_todays_meetings":
            with st.spinner("Syncing and fetching today's meetings..."):
                meetings = ct.get_todays_meetings(sync=True)

            if not meetings:
                response = "No meetings scheduled for today."
            else:
                response = generate_natural_response_for_meetings(meetings, user_input)

            st.session_state.messages.append({"role": "assistant", "content": response})
            with st.chat_message("assistant"):
                st.markdown(response)
            st.stop()

        # Handle: create_meeting (structured intent)
        if intent_name == "create_meeting":
            params = params or {}
            # Build a compact natural input to normalize date/time/duration
            parts = []
            if params.get("title"): parts.append(params.get("title"))
            if params.get("date"): parts.append(params.get("date"))
            if params.get("time"): parts.append(params.get("time"))
            if params.get("duration_minutes"): parts.append(str(params.get("duration_minutes")) + " mins")
            if params.get("participants"): parts.append(", ".join(params.get("participants")))
            if params.get("location"): parts.append(params.get("location"))

            combined = " ".join(parts).strip()

            # Use existing extractor to produce canonical fields
            data = extract_from_input(combined) if combined else {}

            # If extractor did not find required fields, ask for the missing one
            required = ["title", "date", "time"]
            missing = [f for f in required if not data.get(f)]
            if missing:
                next_field = missing[0]
                st.session_state.meeting_data = data
                st.session_state.awaiting_field = next_field
                with st.spinner("Composing follow-up…"):
                    question = ask_for_missing_field(next_field, data)

                entry = {"role": "assistant", "content": question, "field_tag": _field_tag(next_field), "progress_data": dict(data)}
                st.session_state.messages.append(entry)
                with st.chat_message("assistant"):
                    st.markdown(f'<div class="field-tag">Needs · {_field_tag(next_field)}</div>', unsafe_allow_html=True)
                    st.markdown(question)
                    st.markdown(_progress_html(data), unsafe_allow_html=True)
                st.stop()

            # All required fields present: create the meeting
            try:
                with st.spinner("Creating event in Google Calendar…"):
                    result = ct.create_meeting(data)

                # success
                success_msg = generate_success_message(data)
                link = result.get("htmlLink")
                resp = f"✅ Meeting created: {data.get('title')} at {data.get('time')}."
                if link:
                    resp += f" Open: {link}"

                st.session_state.messages.append({"role": "assistant", "content": resp})
                with st.chat_message("assistant"):
                    st.markdown(success_msg)
                    if link:
                        st.markdown(f"[Open in Google Calendar]({link})")
                st.stop()
            except Exception as e:
                st.error(f"Failed to create meeting: {e}")
                st.stop()

        #  CASE 1 — answering a missing field

        if st.session_state.awaiting_field:
            field = st.session_state.awaiting_field

            with st.spinner(f"Reading your {_field_tag(field).lower()}…"):
                extracted = extract_single_field(field, user_input)

            value = extracted.get(field)

            if value:
                st.session_state.meeting_data[field] = value
                st.session_state.awaiting_field = None
            else:
                with st.spinner("Rephrasing…"):
                    retry_q = ask_for_missing_field(field, st.session_state.meeting_data)

                response_text = f"Hmm, I couldn't quite catch that. {retry_q}"
                tag = _field_tag(field)
                entry = {
                    "role": "assistant",
                    "content": response_text,
                    "field_tag": tag,
                    "progress_data": dict(st.session_state.meeting_data),
                }
                st.session_state.messages.append(entry)
                with st.chat_message("assistant"):
                    st.markdown(f'<div class="field-tag">Needs · {tag}</div>', unsafe_allow_html=True)
                    st.markdown(response_text)
                    st.markdown(_progress_html(st.session_state.meeting_data), unsafe_allow_html=True)
                st.stop()

            data = st.session_state.meeting_data

        # ═══════════════════════════════════════
        #  CASE 2 — fresh meeting request
        # ═══════════════════════════════════════

        else:
            with st.spinner("Parsing your meeting details…"):
                data = extract_from_input(user_input)

            st.session_state.meeting_data.update(data)
            data = st.session_state.meeting_data

        # ── defaults ──
        if not data.get("duration_minutes"): data["duration_minutes"] = 60
        if not data.get("location"):         data["location"]         = "Google Meet"
        if not data.get("participants"):     data["participants"]     = []

        # ── check missing ──
        missing_fields = [
            f for f in REQUIRED_FIELDS
            if not data.get(f) or str(data.get(f)) in ("", "None")
        ]

        #  ASK MISSING FIELD  (LLM-generated)

        if missing_fields:
            next_field = missing_fields[0]
            st.session_state.awaiting_field = next_field

            with st.spinner("Composing follow-up…"):
                question = ask_for_missing_field(next_field, data)

            tag = _field_tag(next_field)
            entry = {
                "role": "assistant",
                "content": question,
                "field_tag": tag,
                "progress_data": dict(data),
            }
            st.session_state.messages.append(entry)
            with st.chat_message("assistant"):
                st.markdown(f'<div class="field-tag">Needs · {tag}</div>', unsafe_allow_html=True)
                st.markdown(question)
                st.markdown(_progress_html(data), unsafe_allow_html=True)

        #  ALL FIELDS PRESENT — CREATE EVENT

        else:
            with st.spinner("Connecting to Google Calendar…"):
                service = get_calendar_service()
                result  = create_calendar_event(service, data)

            # Save meeting to database for reminder service
            save_meeting(
                data,
                result.get("htmlLink"),
                result.get("id")
            )

            with st.spinner("Writing your confirmation…"):
                success_msg = generate_success_message(data)

            participants_line = (
                ", ".join(data["participants"]) if data.get("participants") else "Just you"
            )

            success_html = f"""
            <div class="success-card">
            <div class="sc-header">
                <div class="sc-icon">✅</div>
                <div>
                <div class="sc-title">Meeting Scheduled!</div>
                <div class="sc-subtitle">event created · google calendar</div>
                </div>
            </div>
            <p class="sc-msg">{success_msg}</p>
            </div>"""

            details_md = f"""
            | | |
            |---|---|
            | 📌 | **{data.get('title', '—')}** |
            | 📅 | `{data.get('date')}` |
            | ⏰ | `{data.get('time')}` |
            | ⏱ | `{data.get('duration_minutes')} min` |
            | 📍 | `{data.get('location')}` |
            | 👥 | `{participants_line}` |

            Want to schedule another? Just describe it!
            """
            entry = {
                "role": "assistant",
                "content": details_md,
                "success_html": success_html,
            }
            st.session_state.messages.append(entry)

            with st.chat_message("assistant"):
                st.markdown(success_html, unsafe_allow_html=True)
                st.markdown(details_md)
                st.link_button("🔗 Open in Google Calendar", result.get("htmlLink"))

            st.session_state.meeting_data   = {}
            st.session_state.awaiting_field = None

    except Exception as e:
        error_response = f"❌ Something went wrong: {str(e)}"
        st.session_state.messages.append({"role": "assistant", "content": error_response})
        with st.chat_message("assistant"):
            st.error(error_response)
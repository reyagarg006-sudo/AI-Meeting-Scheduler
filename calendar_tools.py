from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

from main import get_calendar_service, create_calendar_event
from calendar_sync import sync_google_calendar
from database import get_todays_meetings as db_get_todays_meetings, save_meeting


def create_meeting(data: dict) -> Dict[str, Any]:
    """Create a meeting in Google Calendar and save it to the local DB.

    Returns the Google Calendar API `event` result dict.
    """
    service = get_calendar_service()
    result = create_calendar_event(service, data)

    # Persist in local DB for reminders / summaries
    save_meeting(
        data,
        result.get("htmlLink"),
        result.get("id")
    )

    return result


def get_todays_meetings(sync: bool = False) -> List[Dict[str, Any]]:
    """Return today's meetings from the local DB as list of dicts.

    If `sync` is True, perform a Google Calendar sync first.
    """
    if sync:
        sync_google_calendar()

    rows = db_get_todays_meetings()

    meetings = []
    for row in rows:
        # row expected: title, time, participants, location, event_link
        title, time, participants, location, event_link = row
        meetings.append({
            "title": title,
            "time": time,
            "participants": participants,
            "location": location,
            "event_link": event_link,
        })

    return meetings


def get_calendar_events(start_date: str, end_date: str) -> List[Dict[str, Any]]:
    """Fetch events from Google Calendar between two inclusive dates."""
    service = get_calendar_service()

    time_min = f"{start_date}T00:00:00Z"
    time_max = f"{end_date}T23:59:59Z"

    events_result = service.events().list(
        calendarId='primary',
        timeMin=time_min,
        timeMax=time_max,
        singleEvents=True,
        orderBy='startTime'
    ).execute()

    items = events_result.get('items', [])
    meetings = []
    for event in items:
        start_value = event['start'].get('dateTime') or event['start'].get('date')
        if not start_value:
            continue

        if 'T' in start_value:
            event_date = start_value[:10]
            event_time = start_value[11:16]
        else:
            event_date = start_value
            event_time = ""

        meetings.append({
            "title": event.get('summary', 'Untitled'),
            "date": event_date,
            "time": event_time,
            "location": event.get('location', ''),
            "event_link": event.get('htmlLink', ''),
        })

    return meetings


def get_meetings_next_hours(hours: int = 6, sync: bool = False) -> List[Dict[str, Any]]:
    """Return meetings occurring in the next `hours` hours.

    Uses the local DB; set `sync=True` to refresh from Google Calendar first.
    """
    if sync:
        sync_google_calendar()

    now = datetime.now()
    end_dt = now + timedelta(hours=hours)

    # Fetch candidate meetings for the date range
    start_date = now.strftime("%Y-%m-%d")
    end_date = end_dt.strftime("%Y-%m-%d")

    rows = []
    # Reuse db_get_todays_meetings when window is today only
    if start_date == end_date:
        rows = db_get_todays_meetings()
    else:
        # collect for each date in range
        cur = now
        while cur.date() <= end_dt.date():
            rows.extend(_get_meetings_for_date(cur.strftime("%Y-%m-%d")))
            cur = cur + timedelta(days=1)

    meetings = []
    for r in rows:
        title, time, participants, location, event_link = r
        try:
            dt = datetime.fromisoformat(f"{_guess_date_from_time(time)}T{time}:00")
        except Exception:
            # Fallback: attempt combine using today's date
            try:
                dt = datetime.fromisoformat(f"{now.strftime('%Y-%m-%d')}T{time}:00")
            except Exception:
                continue

        # If dt has no date info, skip; else compare full datetime
        if now <= dt <= end_dt:
            meetings.append({
                "title": title,
                "datetime": dt,
                "time": time,
                "participants": participants,
                "location": location,
                "event_link": event_link,
            })

    # sort by datetime
    meetings.sort(key=lambda m: m["datetime"])
    return meetings


def check_availability(start: Any, end: Any) -> Dict[str, Any]:
    """Check calendar availability between `start` and `end`.

    `start` and `end` may be datetime objects or ISO-formatted strings.
    Returns a dict: {"available": bool, "conflicts": [events...]}
    """
    # Normalize inputs to RFC3339 strings with timezone information
    def _to_rfc3339(t: Any) -> str:
        if isinstance(t, str):
            dt = datetime.fromisoformat(t)
        elif isinstance(t, datetime):
            dt = t
        else:
            raise ValueError("start/end must be datetime or ISO string")

        if dt.tzinfo is None:
            local_tz = datetime.now().astimezone().tzinfo
            dt = dt.replace(tzinfo=local_tz)
        return dt.isoformat()

    time_min = _to_rfc3339(start)
    time_max = _to_rfc3339(end)

    service = get_calendar_service()
    tz_name = getattr(datetime.now().astimezone().tzinfo, 'zone', None)
    request_args = {
        'calendarId': 'primary',
        'timeMin': time_min,
        'timeMax': time_max,
        'singleEvents': True,
        'orderBy': 'startTime',
    }
    if tz_name:
        request_args['timeZone'] = tz_name

    events_result = service.events().list(**request_args).execute()

    items = events_result.get('items', [])

    conflicts = []
    for e in items:
        conflicts.append({
            "title": e.get('summary', 'Untitled'),
            "start": e['start'].get('dateTime', e['start'].get('date')),
            "end": e['end'].get('dateTime', e['end'].get('date')),
            "location": e.get('location', ''),
            "id": e.get('id'),
        })

    return {"available": len(conflicts) == 0, "conflicts": conflicts}


def _get_meetings_for_date(date_str: str) -> List[tuple]:
    """Helper to fetch raw DB rows for a specific date using existing DB API."""
    # Use the database module directly to avoid circular imports in some flows
    import sqlite3
    from database import DB_NAME

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
    SELECT
        title,
        time,
        participants,
        location,
        event_link
    FROM meetings
    WHERE date = ?
    ORDER BY time
    """, (date_str,))
    rows = cursor.fetchall()
    conn.close()
    return rows


def _guess_date_from_time(time_str: str) -> str:
    """Helper: when only a time is stored, guess today's date for parsing.

    This is a simple helper used when meeting rows lack explicit date info.
    """
    return datetime.now().strftime('%Y-%m-%d')

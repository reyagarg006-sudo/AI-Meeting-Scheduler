from main import get_calendar_service
import sqlite3

DB_NAME = "meetings.db"


def sync_google_calendar():

    print("\n🔄 Syncing Google Calendar...")

    service = get_calendar_service()

    conn = sqlite3.connect(DB_NAME)

    cursor = conn.cursor()

    # CLEAR OLD DATA
    cursor.execute("""
    DELETE FROM meetings
    """)

    conn.commit()

    # FETCH EVENTS
    events_result = service.events().list(
        calendarId='primary',
        singleEvents=True,
        orderBy='startTime'
    ).execute()

    events = events_result.get('items', [])

    for event in events:

        title = event.get("summary", "Untitled")

        start = event["start"].get(
            "dateTime",
            ""
        )

        if not start:
            continue

        date = start[:10]

        time = start[11:16]

        location = event.get(
            "location",
            "Google Meet"
        )

        event_link = event.get(
            "htmlLink",
            ""
        )

        google_event_id = event.get(
            "id",
            ""
        )

        attendees = event.get(
            "attendees",
            []
        )

        participants = ", ".join([
            attendee.get("email", "")
            for attendee in attendees
        ])

        cursor.execute("""
        INSERT INTO meetings (

            title,
            date,
            time,
            participants,
            location,
            event_link,
            google_event_id

        )

        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (

            title,
            date,
            time,
            participants,
            location,
            event_link,
            google_event_id

        ))

    conn.commit()

    conn.close()

    print("✅ Google Calendar synced successfully")


if __name__ == "__main__":

    sync_google_calendar()
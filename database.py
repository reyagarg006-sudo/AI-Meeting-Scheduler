import sqlite3
from datetime import datetime

DB_NAME = "meetings.db"


# CREATE TABLE

def create_table():

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS meetings (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        title TEXT,
        date TEXT,
        time TEXT,

        duration INTEGER,

        participants TEXT,

        location TEXT,

        event_link TEXT,

        reminder_sent INTEGER DEFAULT 0,

        google_event_id TEXT UNIQUE,

        summary_sent INTEGER DEFAULT 0
    )
    """)

    conn.commit()
    conn.close()

    print("✅ meetings table ready")


# SAVE MEETING

def save_meeting(
    data,
    event_link,
    google_event_id
):

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    participants = ", ".join(
        data.get("participants", [])
    )

    cursor.execute("""
    INSERT INTO meetings (

        title,
        date,
        time,
        duration,
        participants,
        location,
        event_link,
        google_event_id
    )

    VALUES (?, ?, ?, ?, ?, ?, ?, ?)

    """, (

        data.get("title"),
        data.get("date"),
        data.get("time"),
        data.get("duration_minutes", 60),
        participants,
        data.get("location", "Google Meet"),
        event_link,
        google_event_id

    ))

    conn.commit()
    conn.close()

    print("✅ Meeting saved to database")


# GET UPCOMING MEETINGS

def get_upcoming_meetings():

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
    SELECT
        id,
        title,
        date,
        time,
        duration,
        participants,
        location,
        event_link,
        reminder_sent
    FROM meetings
    WHERE reminder_sent = 0
    """)

    rows = cursor.fetchall()

    conn.close()

    return rows


# MARK REMINDER SENT

def mark_reminder_sent(meeting_id):

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
    UPDATE meetings
    SET reminder_sent = 1
    WHERE id = ?
    """, (meeting_id,))

    conn.commit()
    conn.close()

    print(f"✅ Reminder marked sent for meeting ID {meeting_id}")


# GET COMPLETED MEETINGS

def get_completed_meetings():

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
    SELECT
        id,
        title,
        date,
        time,
        duration,
        participants,
        location,
        event_link,
        summary_sent
    FROM meetings
    WHERE summary_sent = 0
    """)

    rows = cursor.fetchall()

    conn.close()

    return rows


# MARK SUMMARY SENT

def mark_summary_sent(meeting_id):

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
    UPDATE meetings
    SET summary_sent = 1
    WHERE id = ?
    """, (meeting_id,))

    conn.commit()
    conn.close()

    print(f"✅ Summary marked sent for meeting ID {meeting_id}")

# GET TODAY'S MEETINGS

def get_todays_meetings():

    conn = sqlite3.connect(DB_NAME)

    cursor = conn.cursor()

    today = datetime.now().strftime("%Y-%m-%d")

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
    """, (today,))

    rows = cursor.fetchall()

    conn.close()

    return rows

# RUN FILE DIRECTLY

if __name__ == "__main__":

    create_table()
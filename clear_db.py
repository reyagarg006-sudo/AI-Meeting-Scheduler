# DELETE OLD TEST DATA

import sqlite3

conn = sqlite3.connect("meetings.db")
cursor = conn.cursor()

cursor.execute("DELETE FROM meetings")

conn.commit()
conn.close()

print("✅ All meetings deleted")
import sqlite3

connection = sqlite3.connect("jobs.db")

cursor = connection.cursor()

cursor.execute("""
    CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY,
        source TEXT NOT NULL,
        source_id TEXT NOT NULL,
        title TEXT NOT NULL,
        company TEXT NOT NULL,
        city TEXT,
        expires_at TEXT NOT NULL,
        is_published INTEGER NOT NULL DEFAULT 0,
        UNIQUE(source, source_id)
    )
""")

connection.commit()
connection.close()

print("Database initialized successfully.")
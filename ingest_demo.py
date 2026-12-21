import sqlite3
from datetime import date, timedelta


def save_job(connection, job):
    source, source_id, title, company, city, expires_at = job

    if date.fromisoformat(expires_at) < date.today():
        return "expired"

    cursor = connection.execute("""
        INSERT INTO jobs (
            source, source_id, title,
            company, city, expires_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(source, source_id) DO NOTHING
    """, job)

    if cursor.rowcount == 1:
        return "inserted"

    return "duplicate"


today = date.today()

active_job = (
    "demo", "001", "Data Analyst",
    "Example Company", "Tehran",
    (today + timedelta(days=7)).isoformat()
)

expired_job = (
    "demo", "002", "Marketing Specialist",
    "Test Company", "Tehran",
    (today - timedelta(days=7)).isoformat()
)

jobs = [active_job, active_job, expired_job]

connection = sqlite3.connect("jobs.db")
new_count = 0

with connection:
    for job in jobs:
        result = save_job(connection, job)
        print(f"{job[2]}: {result}")

        if result == "inserted":
            new_count += 1

connection.close()

print(f"New jobs: {new_count}")
import sqlite3
from datetime import date

connection = sqlite3.connect("jobs.db")

jobs = connection.execute("""
    SELECT title, company, city, expires_at, source
    FROM jobs
    WHERE is_published = 0
    AND expires_at >= ?
    ORDER BY id
""", (date.today().isoformat(),)).fetchall()

connection.close()

if not jobs:
    print("No jobs ready for publication.")

for title, company, city, expires_at, source in jobs:
    message = (
        f"Job Title: {title}\n"
        f"Company: {company}\n"
        f"Location: {city}\n"
        f"Deadline: {expires_at}\n"
        f"Source: {source}"
    )

    print(message)
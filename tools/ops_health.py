"""Read-only production watchdog. Never poll, send, retry or initialize a DB."""
import io
import json
import os
import re
from contextlib import redirect_stdout, redirect_stderr
from datetime import UTC, date, datetime, timedelta

import requests

from storage.connection import CLOUD_DB, database_connection
from tools.telegram_smoke import verify_connection


def expiry(value, today):
    if not value:
        return "unknown"
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return "invalid_metadata"
    try:
        remaining = (date.fromisoformat(value) - today).days
    except ValueError:
        return "invalid_metadata"
    if remaining <= 0:
        return "due"
    return "due_soon" if remaining <= 7 else "ok"


def telegram():
    verify_connection(production=True)
    return "ok"


def journal(now, metrics):
    destination = str(int(os.environ["TELEGRAM_PRODUCTION_CHAT_ID"]))
    with database_connection(CLOUD_DB) as db:
        # The publisher blocks on ANY unresolved claim. Allow an active cycle
        # its entire time budget before flagging an abandoned attempt.
        oldest, latest = db.execute("""
            SELECT MIN(CASE WHEN status = 'sending' THEN started_at END),
                   MAX(CASE WHEN status = 'sent' AND destination_id = ?
                            THEN completed_at END)
            FROM publication_attempts
        """, (destination,)).fetchone()
    if latest:
        metrics["last_publication_utc"] = datetime.fromisoformat(latest).replace(tzinfo=UTC).isoformat()
    if oldest:
        age = now - datetime.fromisoformat(oldest).replace(tzinfo=UTC)
        return "review_required" if age >= timedelta(minutes=20) else "in_flight"
    if not latest:
        return "no_history"
    age = now - datetime.fromisoformat(latest).replace(tzinfo=UTC)
    if age < timedelta(0):
        return "clock_error"
    return "quiet_24h" if age >= timedelta(hours=24) else "ok"


def schedule(now, metrics):
    repo = os.environ["GITHUB_REPOSITORY"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        return "invalid_metadata"
    url = f"https://api.github.com/repos/{repo}/actions/workflows/cloud-aggregator.yml/runs"
    response = requests.get(
        url, params={"branch": "main", "event": "schedule", "per_page": 20},
        headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]},
        timeout=15, allow_redirects=False,
    )
    if response.status_code != 200:
        return "api_unavailable"
    runs = response.json()["workflow_runs"]
    if not runs:
        return "no_schedule"
    latest = max(runs, key=lambda row: row["created_at"])
    age = now - datetime.fromisoformat(latest["created_at"])
    metrics["last_scheduled_start_utc"] = datetime.fromisoformat(latest["created_at"]).isoformat()
    successes = [datetime.fromisoformat(row["created_at"]) for row in runs
                 if row["status"] == "completed" and row["conclusion"] == "success"]
    if successes:
        metrics["last_successful_scheduled_start_utc"] = max(successes).isoformat()
    if age < timedelta(minutes=-5):
        return "clock_error"
    if age >= timedelta(hours=12):
        return "stale"
    completed = [row for row in runs if row["status"] == "completed"]
    if not completed:
        return "no_completed_run"
    last = max(completed, key=lambda row: row["created_at"])
    if last["conclusion"] != "success":
        return "last_failed"
    if now - datetime.fromisoformat(last["created_at"]) >= timedelta(hours=12):
        return "stale_success"
    return "ok"


def run(now):
    checks = {
        "telegram": telegram,
        "turso_journal": lambda: journal(now, metrics),
        "cloud_schedule": lambda: schedule(now, metrics),
        "telegram_expiry": lambda: expiry(os.getenv("TELEGRAM_TOKEN_EXPIRES_ON"), now.date()),
        "turso_expiry": lambda: expiry(os.getenv("TURSO_TOKEN_EXPIRES_ON"), now.date()),
    }
    failed = False
    for name, check in checks.items():
        metrics = {}
        try:
            # Raw dependency messages and exception text may contain secrets.
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result = check()
        except (Exception, SystemExit):
            result = "check_failed"
        level = "error"
        if result in ("ok", "in_flight"):
            level = "info"
        elif result in ("due_soon", "quiet_24h", "no_history", "unknown"):
            level = "warning"
        print(json.dumps({"check": name, "status": result, "level": level,
                          "health_utc": now.isoformat(), **metrics}), flush=True)
        if level != "info" and os.getenv("GITHUB_ACTIONS") == "true":
            print(f"::{level} title=Aggregator health::{name} {result}", flush=True)
        failed |= level == "error"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(run(datetime.now(UTC)))

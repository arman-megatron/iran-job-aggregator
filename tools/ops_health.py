"""Read-only production watchdog. Never poll, send, retry or initialize a DB."""
import base64
import binascii
import io
import json
import os
import re
from contextlib import redirect_stdout, redirect_stderr
from datetime import UTC, date, datetime, timedelta

import requests

from collectors.editorial import collect_batch
from collectors.telegram_channel import TelegramCollector
from publishers.production import PreflightFailure
from storage.connection import CLOUD_DB, database_connection
from tools.telegram_smoke import verify_connection
from tools.daily_metrics import journal_window

# Two missed half-hour slots plus tolerance for GitHub's best-effort scheduler.
SCHEDULE_WARN = timedelta(minutes=75)
SCHEDULE_STALE = timedelta(hours=3)
IDLE_LIMIT = timedelta(hours=12)


def whole_minutes(delta):
    return int(delta.total_seconds() // 60)


def expiry(value, today, metrics=None):
    if not value:
        return "unknown"
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return "invalid_metadata"
    try:
        remaining = (date.fromisoformat(value) - today).days
    except ValueError:
        return "invalid_metadata"
    if metrics is not None:
        metrics["days_until_deadline"] = remaining
    if remaining <= 0:
        return "due"
    if remaining == 1:
        return "due_tomorrow"
    return "due_soon" if remaining <= 7 else "ok"


def _turso_claim(token):
    """Read an untrusted expiration hint, never a credential validity decision."""
    if not token or len(token) > 16384:
        return "unknown", None
    parts = token.split(".", 2)
    if len(parts) != 3 or not all(re.fullmatch(r"[A-Za-z0-9_-]+", p) for p in parts):
        return "unknown", None
    payload = parts[1]
    try:
        raw = base64.b64decode(payload + "=" * (-len(payload) % 4), altchars=b"-_", validate=True)
        claims = json.loads(raw.decode("utf-8"))
        if not isinstance(claims, dict):
            return "unknown", None
        if "exp" not in claims:
            return "no_exp_claim", None
        if type(claims["exp"]) not in (int, float):
            return "unknown", None
        return "unverified_exp", datetime.fromtimestamp(claims["exp"], UTC).date()
    except (ValueError, OverflowError, OSError, binascii.Error, RecursionError):
        return "unknown", None


def turso_expiry(today, metrics):
    source, hint = _turso_claim(os.getenv("TURSO_AUTH_TOKEN"))
    metrics["claim_status"] = source
    metadata = os.getenv("TURSO_TOKEN_EXPIRES_ON")
    configured = expiry(metadata, today, metrics)
    if configured == "invalid_metadata":
        return configured
    if hint is None:
        return configured if metadata else source
    if metadata:
        deadline = date.fromisoformat(metadata)
        metrics["dates_differ"] = hint != deadline
        hint = min(hint, deadline)
    result = expiry(hint.isoformat(), today, metrics)
    if result == "ok" and metrics.get("dates_differ"):
        return "check_dates"
    return result


def review(value, today, metrics):
    """Track operator-selected reminders separately from credential deadlines."""
    status = expiry(value, today, metrics)
    return {
        "due": "review_due",
        "due_tomorrow": "review_soon",
        "due_soon": "review_soon",
        "unknown": "not_configured",
    }.get(status, status)


def telegram(metrics=None):
    try:
        waiting = verify_connection(production=True)
    except PreflightFailure as error:
        if metrics is not None:
            metrics["preflight_stage"] = error.stage
        raise
    if metrics is not None and type(waiting) is int and waiting >= 0:
        # Bot-wide updates are a conservative signal, not a count of jobs.
        metrics["pending_updates"] = waiting
    return "ok"


def supply(today, metrics):
    """Count potential work without consuming updates or fetching database job text."""
    collector = TelegramCollector.from_environment(quiet=True, production=True)
    intake = collector.source_chat_id
    ids = sorted(str(i) for i in collector.source_chat_ids)
    batch = collect_batch(intake, today=today, diagnostics=metrics)
    metrics["editorial_current"] = len(batch)
    # Count conservatively, before deduplication or publication checks.
    with database_connection(CLOUD_DB) as db:
        pending, = db.execute(f"""
            SELECT COUNT(*) FROM jobs
            WHERE is_published=0 AND expires_at>=? AND (
                (source='curated-link' AND substr(source_id,1,instr(source_id,':')-1)=?)
                OR (source='telegram' AND substr(source_id,1,instr(source_id,':')-1)
                    IN ({','.join('?' for _ in ids)}))
                OR source LIKE 'web:%')
        """, (today.isoformat(), str(intake), *ids)).fetchone()
        # A current file can be waiting for its first ingestion after a missed push.
        unpublished = 0
        if batch:
            placeholders = ",".join("?" for _ in batch)
            sent, = db.execute(f"""
                SELECT COUNT(DISTINCT source_id) FROM jobs
                WHERE source='curated-link' AND is_published=1
                  AND source_id IN ({placeholders})
            """, tuple(job[1] for job in batch)).fetchone()
            unpublished = len(batch) - sent
    metrics.update(unpublished_current=unpublished, pending_rows=pending)
    if pending or unpublished:
        return "potential_work"
    return "batch_exhausted" if batch else "no_current_input"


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
        # Supplementary observation only. Do not mask the existing safety checks.
        try:
            metrics["utc_journal"] = journal_window(db, now.astimezone(UTC).date(), destination)
        except Exception:
            metrics["utc_journal"] = None
    if latest:
        published = datetime.fromisoformat(latest).replace(tzinfo=UTC)
        metrics["last_publication_utc"] = published.isoformat()
        metrics["publication_age_minutes"] = whole_minutes(now - published)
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
    # GitHub's created_at is the trigger creation timestamp, not runner start.
    # Parse before sorting so equivalent offsets are compared chronologically.
    ordered = sorted(
        ((datetime.fromisoformat(row["created_at"]), row) for row in runs),
        key=lambda pair: pair[0], reverse=True,
    )
    latest_at, newest = ordered[0]
    age = now - latest_at
    metrics["last_scheduled_start_utc"] = latest_at.astimezone(UTC).isoformat()
    metrics["schedule_age_minutes"] = whole_minutes(age)
    metrics["schedule_sample_size"] = len(ordered)
    gaps = [a[0] - b[0] for a, b in zip(ordered, ordered[1:])]
    if gaps:
        metrics["max_recent_schedule_gap_minutes"] = whole_minutes(max(gaps))
        metrics["recent_delayed_gaps"] = sum(gap >= SCHEDULE_WARN for gap in gaps)
    successes = [at for at, row in ordered
                 if row["status"] == "completed" and row["conclusion"] == "success"]
    if successes:
        success_at = successes[0]
        metrics["last_successful_scheduled_start_utc"] = success_at.astimezone(UTC).isoformat()
        metrics["successful_schedule_age_minutes"] = whole_minutes(now - success_at)

    if age < timedelta(minutes=-5):
        return "clock_error"
    completed = [(at, row) for at, row in ordered if row["status"] == "completed"]
    if not completed:
        return "no_completed_run"
    last_at, last = completed[0]
    if last["conclusion"] != "success":
        return "last_failed"
    if age >= SCHEDULE_STALE and newest["status"] == "completed":
        return "stale"
    success_age = now - last_at
    if success_age >= SCHEDULE_STALE:
        return "stale_success"
    if age >= SCHEDULE_WARN:
        return "schedule_delayed"
    if success_age >= SCHEDULE_WARN:
        return "success_delayed"
    return "ok"


def run(now):
    today = now.astimezone(UTC).date()
    checks = {
        "telegram": lambda: telegram(metrics),
        "supply": lambda: supply(today, metrics),
        "turso_journal": lambda: journal(now, metrics),
        "cloud_schedule": lambda: schedule(now, metrics),
        "telegram_expiry": lambda: expiry(os.getenv("TELEGRAM_TOKEN_EXPIRES_ON"), today, metrics),
        "turso_expiry": lambda: turso_expiry(today, metrics),
        "telegram_review": lambda: review(os.getenv("TELEGRAM_TOKEN_REVIEW_ON"), today, metrics),
        "turso_review": lambda: review(os.getenv("TURSO_TOKEN_REVIEW_ON"), today, metrics),
    }
    observed = {}
    failed = False
    for name, check in checks.items():
        metrics = {}
        try:
            # Raw dependency messages and exception text may contain secrets.
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result = check()
        except (Exception, SystemExit):
            result = "check_failed"
        observed[name] = (result, metrics)
        if name == "cloud_schedule" and result == "stale":
            # Keep the stale status visible. Only an evidenced idle interval
            # can be a warning. Unknown inputs and active/stuck runs fail closed.
            idle = (observed["telegram"][0] == "ok"
                    and observed["telegram"][1].get("pending_updates") == 0
                    and observed["supply"][0] in ("batch_exhausted", "no_current_input")
                    and observed["turso_journal"][0] in ("ok", "quiet_24h")
                    and metrics.get("successful_schedule_age_minutes", float("inf"))
                    < whole_minutes(IDLE_LIMIT))
            metrics["idle_warning"] = idle
        level = "error"
        if result in ("ok", "in_flight", "not_configured", "potential_work", "batch_exhausted"):
            level = "info"
        elif result in ("due_soon", "quiet_24h", "no_history", "unknown", "no_exp_claim",
                        "review_due", "review_soon", "check_dates", "schedule_delayed",
                        "success_delayed", "no_current_input") or metrics.get("idle_warning"):
            level = "warning"
        print(json.dumps({"check": name, "status": result, "level": level,
                          "health_utc": now.isoformat(), **metrics}), flush=True)
        if level != "info" and os.getenv("GITHUB_ACTIONS") == "true":
            print(f"::{level} title=Aggregator health::{name} {result}", flush=True)
        failed |= level == "error"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(run(datetime.now(UTC)))

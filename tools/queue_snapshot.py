"""Read-only queue and release-policy rehearsal against a sealed local snapshot."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import UTC, date, datetime
import json
import os
from pathlib import Path
import re
import sqlite3

from publishers.cards import public_message
from publishers.production import eligible_for_publication
from publishers.queue_plan import QueueCandidate, plan_queue
from publishers.release_policy import ReleasePolicy, ReleaseWindow
from storage.database import _CROSS_MATCH
from tools.database_backup import digest, inspect, read_only, standalone
from tools.stability_report import read_json

MAX_CANDIDATES = 1000


def timestamp(value, *, journal=False):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})?", value):
        raise ValueError("Invalid timestamp.")
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        if not journal:
            raise ValueError("Explicit offset required.")
        result = result.replace(tzinfo=UTC)
    return result.astimezone(UTC)


def iso_day(value):
    if value is None:
        return None
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Canonical date required.")
    return parsed


def load_policy(document):
    if not isinstance(document, dict) or set(document) != {
            "enabled", "daily_cap", "min_gap_minutes", "windows"}:
        raise ValueError("Explicit policy fields required.")
    windows = document["windows"]
    if not isinstance(windows, list) or len(windows) > 24:
        raise ValueError("Invalid release windows.")
    if any(not isinstance(w, list) or len(w) != 2 for w in windows):
        raise ValueError("Expected start/end minute pairs.")
    policy = ReleasePolicy(document["enabled"], document["daily_cap"],
                           document["min_gap_minutes"], tuple(ReleaseWindow(*w) for w in windows))
    if policy.min_gap_minutes < 15:
        raise ValueError("Rehearsal may not weaken the production pacing floor.")
    return policy


def simulate(path, document, policy, *, now, destination_id, intake_id):
    """Count advisory outcomes without exposing candidate or journal IDs."""
    if not isinstance(policy, ReleasePolicy) or policy.min_gap_minutes < 15:
        raise ValueError("Explicit policy with 15-minute floor required.")
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("Explicit decision time required.")
    now = now.astimezone(UTC)
    if (any(not isinstance(v, str) or not re.fullmatch(r"-[1-9][0-9]*", v)
            for v in (intake_id, destination_id)) or intake_id == destination_id):
        raise ValueError("Distinct explicit numeric intake and destination IDs required.")
    path = Path(path).resolve(strict=True)
    standalone(path)
    checksum = digest(path)
    if not isinstance(document, dict) or set(document) != {"snapshot_sha256", "candidates"}:
        raise ValueError("Snapshot-bound candidate evidence required.")
    if document["snapshot_sha256"] != checksum:
        raise ValueError("Evidence belongs to another snapshot.")
    supplied = document["candidates"]
    if not isinstance(supplied, list) or len(supplied) > MAX_CANDIDATES:
        raise ValueError("Invalid candidate count.")
    totals = inspect(path)
    candidates, seen = [], set()
    excluded = Counter()
    with closing(read_only(path)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        # History is destination-scoped; uncertainty remains global. Legacy
        # flags have no destination or timestamp, so the cap/gap is not proven.
        sends = [timestamp(r[0], journal=True) for r in db.execute(
            "SELECT completed_at FROM publication_attempts WHERE status='sent' AND destination_id=?",
            (destination_id,))]
        if any(t > now for t in sends):
            raise ValueError("Snapshot contains future confirmations.")
        unresolved = bool(totals["uncertain_attempts"] or totals["published_without_journal"])
        scoped_pending = db.execute("""
            SELECT COUNT(*) FROM jobs WHERE source='curated-link' AND is_published=0
              AND substr(source_id, 1, instr(source_id, ':') - 1) = ?
        """, (intake_id,)).fetchone()[0]
        provided_pending = 0
        for evidence in supplied:
            if not isinstance(evidence, dict) or set(evidence) != {
                    "job_id", "queued_at", "reviewed_on_utc", "facts_verified"}:
                raise ValueError("Invalid candidate evidence fields.")
            job_id = evidence["job_id"]
            if type(job_id) is not int or job_id <= 0 or job_id in seen:
                raise ValueError("Candidate IDs must be unique positive integers.")
            seen.add(job_id)
            queued = timestamp(evidence["queued_at"])
            review = iso_day(evidence["reviewed_on_utc"])
            verified = evidence["facts_verified"]
            if type(verified) is not bool or queued > now or (review and review > now.date()):
                raise ValueError("Invalid evidence chronology.")
            row = db.execute(f"""
                SELECT id, title, company, city, expires_at, source, application_url,
                       origin_url, card_json, is_published,
                       EXISTS(SELECT 1 FROM jobs AS other WHERE other.is_published=1
                              AND ({_CROSS_MATCH}))
                FROM jobs WHERE id=? AND substr(source_id, 1, instr(source_id, ':') - 1) = ?
            """, (job_id, intake_id)).fetchone()
            if row is None or row[5] != "curated-link":
                raise ValueError("Candidate not found in curated snapshot scope.")
            if row[9]:
                excluded["already_published"] += 1
                continue
            provided_pending += 1
            if row[10]:
                excluded["cross_source_published_match"] += 1
                continue
            try:
                card = json.loads(row[8]) if row[8] else None
                job = row[:8] + (card,) if isinstance(card, dict) else row[:8]
                eligible = (isinstance(card, dict) and eligible_for_publication(job)
                            and len(public_message(job).encode("utf-16-le")) <= 8000)
            except (ValueError, TypeError, AttributeError, KeyError):
                eligible = False
            if not eligible:
                excluded["public_policy_or_card"] += 1
                continue
            candidates.append(QueueCandidate(str(job_id), queued, iso_day(row[4]), review, verified))
    plan = plan_queue(policy, now=now, candidates=candidates,
                      confirmed_sends=sends, confirmed_candidate_ids=(),
                      unresolved_publication=unresolved)
    standalone(path)
    if digest(path) != checksum:
        raise ValueError("Snapshot changed during rehearsal.")
    reasons = Counter(d.reason for d in plan.decisions)
    reasons.update(excluded)
    return {"schema_version": 1, "tehran_day": plan.tehran_day.isoformat(),
            "snapshot_curated_unpublished": scoped_pending,
            "supplied_candidates": len(supplied),
            "unreviewed_snapshot_curated_unpublished": scoped_pending - provided_pending,
            "confirmed_today_in_snapshot": plan.confirmed_today,
            "global_unresolved_snapshot": totals["uncertain_attempts"],
            "global_legacy_without_journal": totals["published_without_journal"],
            "advisory_selected_count": int(plan.selected_candidate_id is not None),
            "reason_counts": dict(sorted(reasons.items())),
            "live_queue_size": None, "live_state_verified": False,
            "release_authorized": False, "retry_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--at", required=True, help="Explicit offset decision timestamp")
    args = parser.parse_args()
    try:
        result = simulate(args.source, read_json(args.evidence), load_policy(read_json(args.policy)),
                          now=timestamp(args.at),
                          destination_id=os.environ.get("TELEGRAM_PRODUCTION_CHAT_ID"),
                          intake_id=os.environ.get("TELEGRAM_PRODUCTION_SOURCE_CHAT_ID"))
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError,
            RecursionError):
        parser.exit(1, "Invalid private snapshot, policy or evidence.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

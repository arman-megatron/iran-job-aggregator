"""Read-only, count-only triage of unresolved publication attempts.

Operator observations are private inputs, not verified delivery outcomes.
"""

import argparse
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
import json
from pathlib import Path
import sqlite3

from tools.database_backup import SNAPSHOT, digest, inspect, read_only, standalone, verify_backup


MAX_EVIDENCE_BYTES = 64 * 1024
MAX_OBSERVATIONS = 1000


def _timestamp(value, *, require_offset):
    if not isinstance(value, str) or len(value) < 19:
        raise ValueError("Invalid timestamp.")
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None:
        if require_offset:
            raise ValueError("An explicit observation offset is required.")
        timestamp = timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate evidence key.")
        result[key] = value
    return result


def read_evidence(path):
    """Bound the private JSON; never return it in a report or diagnostic."""
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_EVIDENCE_BYTES + 1)
    if len(raw) > MAX_EVIDENCE_BYTES:
        raise ValueError("Evidence exceeds local size limit.")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)


def _validate_observations(evidence, checksum, claims, now):
    if evidence is None:
        return {}
    if (type(evidence) is not dict
            or set(evidence) != {"snapshot_sha256", "observations"}
            or evidence["snapshot_sha256"] != checksum
            or type(evidence["observations"]) is not list
            or len(evidence["observations"]) > MAX_OBSERVATIONS):
        raise ValueError("Evidence does not match the snapshot format or identity.")
    observations = {}
    for item in evidence["observations"]:
        if (type(item) is not dict
                or set(item) != {"job_id", "destination_id", "observed_at",
                                 "outcome", "message_id"}):
            raise ValueError("Invalid observation fields.")
        job = item["job_id"]
        destination = item["destination_id"]
        if (type(job) is not int or job not in claims or job in observations
                or type(destination) is not str or destination != claims[job][0]):
            raise ValueError("Observation does not identify a unique unresolved claim.")
        observed = _timestamp(item["observed_at"], require_offset=True)
        started = _timestamp(claims[job][1], require_offset=False)
        if not started <= observed <= now:
            raise ValueError("Observation time is inconsistent with the claim.")
        outcome = item["outcome"]
        message = item["message_id"]
        if outcome == "reported_found":
            if type(message) is not int or not 1 <= message <= 2**63 - 1:
                raise ValueError("A reported found message needs a positive ID.")
        elif outcome in ("reported_absent", "inconclusive"):
            if message is not None:
                raise ValueError("Unexpected message ID for non-found outcome.")
        else:
            raise ValueError("Unknown observation outcome.")
        observations[job] = (outcome, message)
    return observations


def reconciliation_triage(path, evidence=None, *, now=None):
    """Classify operator evidence without authorizing or executing recovery."""
    now = datetime.now(UTC) if now is None else now
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("An aware UTC-convertible current time is required.")
    now = now.astimezone(UTC)
    path = Path(path).resolve(strict=True)
    standalone(path)
    checksum = digest(path)
    totals = inspect(path)
    claims = {}
    confirmed = set()
    seen = set()
    with closing(read_only(path)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        for job, destination, status, started, message in db.execute("""
            SELECT job_id, destination_id, status, started_at, message_id
            FROM publication_attempts
        """):
            if (type(job) is not int or job <= 0 or job in seen
                    or type(destination) is not str or not destination):
                raise ValueError("Invalid journal identity.")
            seen.add(job)
            if status == "sending":
                claims[job] = (destination, started)
            elif status == "sent":
                if type(message) is not int or message <= 0:
                    raise ValueError("Invalid confirmed message identity.")
                if (destination, message) in confirmed:
                    raise ValueError("Duplicate confirmed message identity.")
                confirmed.add((destination, message))
            else:
                raise ValueError("Invalid journal status.")
        db.rollback()
    standalone(path)
    if digest(path) != checksum or len(claims) != totals["uncertain_attempts"]:
        raise ValueError("Snapshot changed during triage.")

    observations = _validate_observations(evidence, checksum, claims, now)
    reported_messages = Counter(
        (claims[job][0], message) for job, (outcome, message) in observations.items()
        if outcome == "reported_found"
    )
    buckets = {
        "no_observation": 0,
        "inconclusive": 0,
        "reported_absent": 0,
        "reported_found": 0,
        "conflicting_message_evidence": 0,
        "unusable_claim_time": 0,
    }
    for job, (destination, started) in claims.items():
        try:
            if _timestamp(started, require_offset=False) > now:
                raise ValueError("Future claim timestamp.")
        except (ValueError, OverflowError):
            buckets["unusable_claim_time"] += 1
            continue
        if job not in observations:
            buckets["no_observation"] += 1
            continue
        outcome, message = observations[job]
        if outcome == "reported_found" and (
                (destination, message) in confirmed
                or reported_messages[(destination, message)] > 1):
            buckets["conflicting_message_evidence"] += 1
        else:
            buckets[outcome] += 1

    # Even an internally consistent report of absence or presence is not an
    # authoritative external verification. The existing journal remains blocked.
    return {
        "unresolved_claims": len(claims),
        "triage_counts": buckets,
        "snapshot_journal_blocks_publication": bool(claims),
        "live_state_verified": False,
        "recovery_authorized": False,
        "retry_authorized": False,
        "release_authorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source", type=Path, help="Private standalone SQLite snapshot")
    source.add_argument("--bundle", type=Path, help="Private verified F05 backup bundle")
    parser.add_argument("--evidence", type=Path, help="Optional private operator observations JSON")
    args = parser.parse_args()
    try:
        metadata = verify_backup(args.bundle) if args.bundle else None
        path = args.bundle / SNAPSHOT if args.bundle else args.source
        evidence = read_evidence(args.evidence) if args.evidence else None
        if args.evidence and evidence is None:
            raise ValueError("Evidence file cannot be null.")
        result = reconciliation_triage(path, evidence)
        if metadata is not None and digest(path) != metadata["sha256"]:
            raise ValueError("Backup snapshot changed.")
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, OverflowError):
        parser.exit(1, "Reconciliation triage failed; keep the publisher paused and review the private snapshot/evidence.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

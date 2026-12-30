"""Private, count-only cross-check of one bounded source review and proposed batch."""
import argparse
from datetime import datetime, UTC
import json
from pathlib import Path

from collectors.editorial_quality import EditorialRecord, record_digest
from tools.source_coverage import SOURCES, review_summary, _unique_keys

MAX_BYTES = 128 * 1024
MAX_SELECTION = 3


def _read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized handoff")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys)


def handoff(review, candidates, queue, *, today=None):
    """Check selected rows against the actual review report and ready queue structure.

    Queue input remains a local manual attestation, not authenticated evidence.
    Only structural consistency is established; no source or live status verified.
    """
    day = (today or datetime.now(UTC).date()).isoformat()
    summary = review_summary(review)
    if summary["utc_date"] != day:
        raise ValueError("Review date must match the current UTC day")
    if (not isinstance(candidates, list) or len(candidates) > MAX_SELECTION
            or not isinstance(queue, list) or len(queue) != len(candidates)):
        raise ValueError("Expected bounded proposed batch and corresponding queue")
    rows = {}
    for entry in queue:
        if not isinstance(entry, dict) or type(entry.get("source_key")) is not str:
            raise ValueError("Invalid editorial queue entry")
        key = entry["source_key"]
        if key in rows:
            raise ValueError("Repeated queue identity")
        rows[key] = entry
    counts = dict.fromkeys(SOURCES, 0)
    seen = set()
    for item in candidates:
        record = EditorialRecord.from_item(item)
        key = record.source_key
        source = key.rsplit(":", 1)[0]
        if (key in seen or source not in counts or record.effective_status(today) != "current_review"):
            raise ValueError("Invalid candidate identity or freshness")
        seen.add(key)
        entry = rows.get(key, {})
        if (entry.get("queue_status") != "ready_for_editor"
                or entry.get("record_sha256") != record_digest(record)
                or entry.get("status") != "current_review"
                or entry.get("evidence_status") != "manual_attestation_current"
                or entry.get("review_required") is not False):
            raise ValueError("Candidate is not matched to a current ready queue")
        counts[source] += 1
        if counts[source] > summary["sources"][source]["verified"]:
            raise ValueError("Proposed batch exceeds verified source count")
    return {
        "utc_date": day,
        "reviewed": summary["reviewed"],
        "verified_observations": summary["verified"],
        "selected": len(candidates),
        "sources": {name: {**summary["sources"][name], "selected": counts[name]} for name in SOURCES},
        "confirmed_publications": None,
        "remaining_live_queue": None,
        "live_verified": False,
        "publication_approved": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--review", required=True, type=Path)
    parser.add_argument("--batch", required=True, type=Path)
    parser.add_argument("--queue", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = handoff(_read(args.review), _read(args.batch), _read(args.queue))
    except (OSError, ValueError, TypeError, RecursionError, KeyError):
        parser.exit(1, "Invalid private source handoff. No selection authorized.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

"""Audit one private source-review record against actual direct-attempt counts.

Usage: python -m tools.source_attempt_audit --template
       python -m tools.source_attempt_audit --review REVIEW.json --attempts ATTEMPTS.json

Count every direct opening, including unreadable pages, against the 4/12 caps.
This is count-only consistency checking, not evidence, approval or live access.
"""
import argparse
import json
from pathlib import Path

from tools.source_coverage import (
    MAX_PER_REVIEW, MAX_PER_SOURCE, SOURCES, _unique_keys, review_summary,
)


def attempt_template():
    return dict.fromkeys(SOURCES, 0)


def audit_attempts(review, attempts):
    summary = review_summary(review)
    if not isinstance(attempts, dict) or set(attempts) != set(SOURCES):
        raise ValueError("Expected direct-attempt count for every allowed source")
    if any(type(n) is not int or not 0 <= n <= MAX_PER_SOURCE
           for n in attempts.values()):
        raise ValueError("Invalid source attempt count")
    total = sum(attempts.values())
    if total > MAX_PER_REVIEW:
        raise ValueError("Direct attempt budget exceeded")
    rows = {}
    for name in SOURCES:
        row = summary["sources"][name]
        tried = attempts[name]
        if tried < row["reviewed"]:
            raise ValueError("Reviewed exceeds direct attempts")
        if row["status"] in ("unchecked", "search_only") and tried:
            raise ValueError("Direct attempts cannot be unchecked/search-only")
        rows[name] = {
            "status": row["status"],
            "attempted": tried,
            "reviewed": row["reviewed"],
            "verified": row["verified"],
            "rejected": dict(row["rejected"]),
            "attempted_not_reviewed": tried - row["reviewed"],
            "source_attempt_budget_remaining": MAX_PER_SOURCE - tried,
        }
    return {
        "utc_date": summary["utc_date"],
        "sources": rows,
        "statuses": summary["statuses"],
        "attempted": total,
        "reviewed": summary["reviewed"],
        "verified": summary["verified"],
        "attempted_not_reviewed": total - summary["reviewed"],
        "total_attempt_budget_remaining": MAX_PER_REVIEW - total,
        "access_independently_verified": False,
        "eligibility_independently_verified": False,
        "market_coverage_proven": False,
        "publication_authorized": False,
    }


def _read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError("Oversized input")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", action="store_true")
    parser.add_argument("--review", type=Path)
    parser.add_argument("--attempts", type=Path)
    args = parser.parse_args(argv)
    if args.template and not args.review and not args.attempts:
        result = attempt_template()
    elif not args.template and args.review and args.attempts:
        try:
            result = audit_attempts(_read(args.review), _read(args.attempts))
        except (OSError, ValueError, RecursionError, TypeError):
            parser.exit(1, "Invalid source review or attempt counts.\n")
    else:
        parser.error("Use --template or both --review and --attempts")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

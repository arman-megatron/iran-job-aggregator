"""Plan a bounded, manual review of supplied links across the 11 allowed sources.

No network access, crawling, account access, date inference, verification or
publication. A plan is not a review. All observations and previous attempts
must be supplied by the operator for the same run.
"""

import argparse
from collections import deque
import json
from pathlib import Path
import subprocess

from collectors.editorial_quality import EditorialRecord, load_items
from collectors.listing_links import listing_link
from tools.editorial_review import git_history, legacy_history
from tools.source_coverage import (
    MAX_PER_REVIEW, MAX_PER_SOURCE, SOURCES, STATUSES, _unique_keys,
)

MAX_SELECTION = 3
MAX_INPUT_BYTES = 160 * 1024
MAX_HISTORY_BATCHES = 30
OMISSION_REASONS = (
    "unsupported", "out_of_scope", "source_mismatch", "duplicate_input",
    "already_attempted", "in_prior_history", "blocked", "deferred",
)


def template():
    """Blank private plan inputs; each source has to be represented."""
    return {
        "selected": 0,
        "sources": {
            name: {"status": "unchecked", "attempted": [], "leads": []}
            for name in SOURCES
        },
    }


def _links(values):
    if (not isinstance(values, list) or len(values) > MAX_PER_SOURCE
            or not all(isinstance(value, str) and len(value) <= 2500 for value in values)):
        raise ValueError("Expected bounded list of links")
    return values


def _source(key):
    return key.rsplit(":", 1)[0]


def plan_review(record, prior_keys=()):
    """Return original-page review suggestions, with attempted-budget accounting.

    Each prior direct attempt, including an access failure, counts against the
    source and overall limits. Unchecked sources may have supplied links, but
    must remain unchecked until actual inspection. Blocked sources are never
    proposed for another attempt. Supply up to four manually identified links
    per source; list them in operator-assessed freshness order, without guessing
    dates. Sources with the fewest attempts receive the next available slot.
    This does not replace the independently recorded source_coverage review.
    """
    if not isinstance(record, dict) or set(record) != {"selected", "sources"}:
        raise ValueError("Expected one private discovery record")
    selected, rows = record["selected"], record["sources"]
    if (type(selected) is not int or not 0 <= selected <= MAX_SELECTION
            or not isinstance(rows, dict) or set(rows) != set(SOURCES)):
        raise ValueError("Invalid selected count or source coverage")

    attempted_counts = {}
    attempted = set()
    for name in SOURCES:
        row = rows[name]
        if (not isinstance(row, dict) or set(row) != {"status", "attempted", "leads"}
                or row["status"] not in STATUSES):
            raise ValueError("Invalid source row")
        previous = _links(row["attempted"])
        _links(row["leads"])
        if previous and row["status"] in ("unchecked", "search_only"):
            raise ValueError("Unchecked/search-only source cannot have prior direct attempts")
        if not previous and row["status"] == "verified":
            raise ValueError("Verified source must have a prior direct attempt")
        attempted_counts[name] = len(previous)
        for link in previous:
            try:
                key, _, _ = listing_link(link)
            except ValueError:
                continue  # Failed/malformed requests still consume their slot.
            if _source(key) != name:
                raise ValueError("Prior attempt belongs to another or unsupported source")
            attempted.add(key)

    total_attempted = sum(attempted_counts.values())
    if not selected <= total_attempted <= MAX_PER_REVIEW:
        raise ValueError("Invalid total direct-attempt or selected count")

    prior_keys = set(prior_keys)
    queues = {name: deque() for name in SOURCES}
    omitted = dict.fromkeys(OMISSION_REASONS, 0)
    seen = set()
    for name in SOURCES:
        row = rows[name]
        for link in row["leads"]:
            try:
                key, url, _ = listing_link(link)
            except ValueError:
                omitted["unsupported"] += 1
                continue
            if _source(key) not in SOURCES:
                omitted["out_of_scope"] += 1
                continue
            if _source(key) != name:
                omitted["source_mismatch"] += 1
                continue
            if key in seen:
                omitted["duplicate_input"] += 1
                continue
            seen.add(key)
            if key in attempted:
                omitted["already_attempted"] += 1
            elif key in prior_keys:
                omitted["in_prior_history"] += 1
            elif row["status"] == "blocked":
                omitted["blocked"] += 1
            else:
                queues[name].append({"source": name, "source_key": key, "url": url})

    remaining = MAX_PER_REVIEW - total_attempted
    proposed_counts = dict.fromkeys(SOURCES, 0)
    planned = []
    # Prefer a first pass across sources before additional attempts; stable
    # source ordering breaks ties. Already attempted sources do not reset.
    if selected < MAX_SELECTION:
        while len(planned) < remaining:
            eligible = [
                name for name in SOURCES if queues[name]
                and attempted_counts[name] + proposed_counts[name] < MAX_PER_SOURCE
            ]
            if not eligible:
                break
            name = min(eligible, key=lambda source: (
                attempted_counts[source] + proposed_counts[source]
            ))
            planned.append(queues[name].popleft())
            proposed_counts[name] += 1
    omitted["deferred"] = sum(len(queue) for queue in queues.values())

    return {
        "selected_reported_before_plan": selected,
        "direct_attempts_reported_before_plan": total_attempted,
        "direct_attempts_remaining_before_plan": remaining,
        "sources": {
            name: {"status_reported": rows[name]["status"],
                   "direct_attempts_reported": attempted_counts[name],
                   "proposed_direct_attempts": proposed_counts[name]}
            for name in SOURCES
        },
        "supplied_leads": sum(len(row["leads"]) for row in rows.values()),
        "planned": planned,
        "not_planned": omitted,
        "source_access_verified": False,
        "eligibility_verified": False,
        "complete_history_proven": False,
        "publication_approved": False,
    }


def _read_record(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("Oversized discovery record")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--template", action="store_true", help="Blank all-source review planning record")
    mode.add_argument("--input", type=Path, help="Local private discovery record")
    parser.add_argument("--history", action="append", type=Path, default=[],
                        help="Current base batch and supplied historical batches")
    parser.add_argument("--history-ref", help="Optional existing local Git ref before the new batch")
    args = parser.parse_args(argv)
    if args.template:
        print(json.dumps(template(), indent=2))
        return
    try:
        if not 1 <= len(args.history) <= MAX_HISTORY_BATCHES:
            raise ValueError("Expected bounded current and historical batches")
        history = legacy_history()
        for path in args.history:
            if path.stat().st_size > 256 * 1024:
                raise ValueError("Oversized history file")
            history.extend(EditorialRecord.from_item(item) for item in load_items(path))
        if args.history_ref:
            records, _ = git_history(args.history_ref, MAX_HISTORY_BATCHES)
            history.extend(records)
        result = plan_review(_read_record(args.input), [row.source_key for row in history])
    except (OSError, ValueError, UnicodeError, RecursionError, subprocess.SubprocessError):
        parser.exit(1, "Invalid or inaccessible private links/history/budget. No review planned.\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

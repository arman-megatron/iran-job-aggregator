"""Plan a bounded manual review of voluntarily supplied LinkedIn post links.

No network, login, search automation, publication, or access verification.
"""
import argparse
import json
import subprocess
from pathlib import Path

from collectors.editorial_quality import EditorialRecord, load_items
from collectors.listing_links import listing_link
from tools.editorial_review import git_history, legacy_history
from tools.source_coverage import MAX_PER_REVIEW, MAX_PER_SOURCE

MAX_DISCOVERED = 12
MAX_INPUT_BYTES = 16 * 1024
MAX_HISTORY_BATCHES = 30


def load_links(path, limit=MAX_DISCOVERED):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("Oversized link input")
    links = json.loads(raw.decode("utf-8-sig"))
    if (not isinstance(links, list) or len(links) > limit
            or not all(isinstance(value, str) for value in links)):
        raise ValueError("Expected bounded list of links")
    return links


def plan_review(links, prior_keys, *, linkedin_attempted, total_attempted,
                attempted_links=(), source_blocked=False):
    """Return candidates for manual original-page checks, not verified vacancies.

    Attempt counts include every direct-page attempt (including inaccessible
    pages). The report excludes exact duplicate post IDs, but never infers
    absence from complete employer/publisher history.
    """
    if (not isinstance(links, list) or len(links) > MAX_DISCOVERED
            or not all(isinstance(value, str) for value in links)):
        raise ValueError("Expected bounded list of links")
    if (type(linkedin_attempted) is not int or type(total_attempted) is not int
            or not 0 <= linkedin_attempted <= MAX_PER_SOURCE
            or not linkedin_attempted <= total_attempted <= MAX_PER_REVIEW
            or type(source_blocked) is not bool):
        raise ValueError("Invalid attempt budget")
    if len(attempted_links) != linkedin_attempted:
        raise ValueError("Expected one entry per prior LinkedIn attempt")
    attempted = set()
    for link in attempted_links:
        if not isinstance(link, str):
            raise ValueError("Invalid prior attempt")
        try:
            key, _, _ = listing_link(link)
        except ValueError:
            continue  # Still counted against the attempt budget.
        if key.startswith("linkedin:post:"):
            attempted.add(key)
    limit = min(MAX_PER_SOURCE - linkedin_attempted,
                MAX_PER_REVIEW - total_attempted)
    if source_blocked:
        limit = 0  # Never plan retries/alternative routes for a blocked source.
    counts = dict.fromkeys(("unsupported", "out_of_scope", "duplicate_input",
                            "already_attempted", "in_prior_history", "deferred"), 0)
    seen = set()
    planned = []
    prior_keys = set(prior_keys)
    for link in links:
        try:
            key, url, _ = listing_link(link)
        except ValueError:
            counts["unsupported"] += 1
            continue
        if not key.startswith("linkedin:post:"):
            counts["out_of_scope"] += 1
        elif key in seen:
            counts["duplicate_input"] += 1
        elif key in attempted:
            counts["already_attempted"] += 1
        elif key in prior_keys:
            counts["in_prior_history"] += 1
        elif len(planned) == limit:
            counts["deferred"] += 1
        else:
            planned.append({"source_key": key, "url": url})
        seen.add(key)
    return {
        "discovered": len(links), "planned": planned,
        "not_planned": counts,
        "linkedin_direct_attempts_remaining_before_plan": MAX_PER_SOURCE - linkedin_attempted,
        "all_direct_attempts_remaining_before_plan": MAX_PER_REVIEW - total_attempted,
        "source_blocked": source_blocked,
        "source_access_verified": False,
        "eligibility_verified": False,
        "complete_history_proven": False,
        "publication_approved": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--links", required=True, type=Path, help="Private JSON list of direct post URL candidates")
    parser.add_argument("--history", required=True, action="append", type=Path,
                        help="Current base batch and supplied prior batch files; repeat as needed")
    parser.add_argument("--history-ref", help="Optional existing local Git ref BEFORE candidate review")
    parser.add_argument("--linkedin-attempted", required=True, type=int)
    parser.add_argument("--total-attempted", required=True, type=int)
    parser.add_argument("--attempted-links", type=Path, help="Private list of every earlier LinkedIn direct attempt, including blocked")
    parser.add_argument("--source-blocked", action="store_true", help="Stop planning if source access was blocked")
    args = parser.parse_args()
    try:
        if len(args.history) > MAX_HISTORY_BATCHES:
            raise ValueError("Too many history files")
        history = legacy_history()
        for path in args.history:
            if path.stat().st_size > 256 * 1024:
                raise ValueError("Oversized history file")
            history.extend(EditorialRecord.from_item(item) for item in load_items(path))
        if args.history_ref:
            records, _ = git_history(args.history_ref, MAX_HISTORY_BATCHES)
            history.extend(records)
        attempted = load_links(args.attempted_links, MAX_PER_SOURCE) if args.attempted_links else []
        result = plan_review(load_links(args.links), [row.source_key for row in history],
                             linkedin_attempted=args.linkedin_attempted,
                             total_attempted=args.total_attempted,
                             attempted_links=attempted, source_blocked=args.source_blocked)
    except (OSError, ValueError, UnicodeError, RecursionError, subprocess.SubprocessError):
        parser.exit(1, "Invalid or inaccessible private links/history/budget. No review planned.\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

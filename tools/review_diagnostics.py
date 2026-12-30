"""Summarize private editorial review outcomes offline, without publishing or approving."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from tools.editorial_review import BATCH, inspect_batch


QUEUE = ("rejected", "hold", "ready_for_editor")
CHECKS = (
    "source_access", "employer_identity", "application_route",
    "share_permission", "vacancy_open", "history_review",
)
HARD_REASONS = frozenset({
    "future_verification", "expired", "exact_duplicate", "confirmed_duplicate",
    *(name + "_rejected" for name in CHECKS),
})
HOLD_REASONS = frozenset({
    "stale_verification", "unknown_work_location", "unknown_role_details",
    "stale_or_mismatched_attestation", "duplicate_review_required",
    "live_application_route_requires_confirmation",
    *(name + "_requires_confirmation" for name in CHECKS if name != "application_route"),
})
TRANSPARENCY = frozenset({
    "identity", "location", "duties", "skills", "experience", "contract",
    "work_mode", "numeric_pay", "deadline", "benefits",
})


def _counts(counter):
    return dict(sorted(counter.items()))


def summarize(results):
    """Count findings from actual review(); findings overlap, dispositions do not.

    Only whitelisted reason names leave the private review. New, unclassified
    outcomes require updating diagnostic definitions, rather than silently
    presenting them as known policy.
    """
    queue = dict.fromkeys(QUEUE, 0)
    reasons = {name: Counter() for name in QUEUE}
    hard, unresolved, completeness = Counter(), Counter(), Counter()
    for result in results:
        disposition = result["queue_status"]
        if disposition not in queue:
            raise ValueError("Unrecognized editorial queue status")
        findings = set(result["review_reasons"])
        missing = set(result["transparency"]["missing"])
        if findings - HARD_REASONS - HOLD_REASONS or missing - TRANSPARENCY:
            raise ValueError("Unrecognized editorial reason or transparency field")
        if (disposition == "rejected" and not findings & HARD_REASONS
                or disposition == "hold" and (findings & HARD_REASONS or not findings)
                or disposition == "ready_for_editor" and findings):
            raise ValueError("Inconsistent editorial queue status")
        queue[disposition] += 1
        reasons[disposition].update(findings)
        hard.update(findings & HARD_REASONS)
        unresolved.update(findings & HOLD_REASONS)
        completeness.update(missing)

    return {
        "diagnostic_schema": 1,
        "evaluated_candidates": sum(queue.values()),
        "queue_status_counts": queue,
        "hard_reason_counts": _counts(hard),
        "unresolved_reason_counts": _counts(unresolved),
        "reason_counts_by_queue_status": {
            name: _counts(counter) for name, counter in reasons.items()
        },
        "transparency_missing_counts": _counts(completeness),
        "reason_counts_may_overlap": True,
        "complete_history_proven": False,
        "discovery_coverage_proven": False,
        "publication_approval": False,
    }


def diagnose(batch, history_paths=(), evidence_path=None, today=None, *,
             history_ref=None, history_limit=30):
    """Reuse the same bounded batch, evidence, and history review logic."""
    return summarize(inspect_batch(batch, history_paths, evidence_path, today,
                                   history_ref=history_ref, history_limit=history_limit))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True,
                        help="Private candidate batch, not a discovery scrape")
    parser.add_argument("--history", action="append", type=Path, default=[])
    parser.add_argument("--history-ref", help="Local base ref BEFORE new batch, e.g. main")
    parser.add_argument("--history-limit", type=int, default=30)
    parser.add_argument("--evidence", type=Path,
                        help="Private, manually completed attestation")
    args = parser.parse_args()
    try:
        # Refuse the default production batch, which is not the pre-edit candidate queue.
        if args.batch.resolve() == BATCH.resolve():
            raise ValueError("Expected a private candidate batch")
        report = diagnose(args.batch, args.history, args.evidence,
                          history_ref=args.history_ref, history_limit=args.history_limit)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        parser.exit(1, "Invalid or inaccessible candidate batch, history, evidence, or reason schema. "
                        "No valid diagnostic counts; resolve inputs before drawing conclusions.\n")


if __name__ == "__main__":
    main()

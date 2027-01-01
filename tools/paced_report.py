"""Offline count-only reconciliation for the bounded editorial push workflow."""
import argparse
import json
import sys

from tools.cycle_reconciliation import STATUSES, _unique_pairs, _validate_summary

SUMMARY = "production_cycle_summary"
CYCLE = "paced_editorial_cycle"
PENDING = "editorial_pending_snapshot"
JOURNAL = "editorial_journal_snapshot"
FIELDS = {
    CYCLE: {"step", "sent", "eligible_before"},
    PENDING: {"step", "pending_in_scope"},
    JOURNAL: {"batch_size", "matched_confirmations", "distinct_receipts", "unresolved"},
}


def require(condition):
    if not condition:
        raise ValueError("Invalid or conflicting run evidence")


def report(run):
    """Use one attempt only. Never infer current queue size from observations."""
    require(isinstance(run, dict) and set(run) == {"run_id", "status", "events"})
    events = run["events"]
    require(type(run["run_id"]) is int and run["run_id"] > 0)
    require(run["status"] in STATUSES and isinstance(events, list) and len(events) <= 32)
    seen = {}
    for row in events:
        require(isinstance(row, dict))
        kind = row.get("event")
        require(isinstance(kind, str))
        if kind == SUMMARY:
            _validate_summary(row)
        else:
            require(kind in FIELDS and set(row) == FIELDS[kind] | {"event"})
            require(all(type(row[k]) is int and 0 <= row[k] <= 3 for k in FIELDS[kind]))
            if kind == CYCLE:
                require(row["step"] in (1, 2) and row["sent"] <= 1 and row["eligible_before"])
            elif kind == PENDING:
                require(row["step"] <= 2)
            else:
                require(row["distinct_receipts"] <= row["matched_confirmations"])
                require(row["matched_confirmations"] + row["unresolved"] <= row["batch_size"])
        key = kind, row.get("step")
        require(key not in seen or seen[key] == row)
        seen[key] = row

    summary = seen.get((SUMMARY, None))
    journal = seen.get((JOURNAL, None), {})
    cycles = {step: row for (kind, step), row in seen.items() if kind == CYCLE}
    pending = {step: row["pending_in_scope"] for (kind, step), row in seen.items()
               if kind == PENDING}
    if summary and (cycles or pending):
        require(summary["sent"] == 1 and summary["editorial_inserted"] > 0)
    if summary and journal:
        require(journal["batch_size"] == summary["editorial_current"])
    for step in (1, 2):
        if step in cycles and step - 1 in pending:
            require(cycles[step]["eligible_before"] <= pending[step - 1])
        if step in cycles and (step in pending or step + 1 in cycles):
            require(cycles[step]["sent"] == 1)
    observed = sum(row["sent"] for row in seen.values() if "sent" in row)
    # A missing snapshot after a successful paced send can hide another step.
    complete = bool(summary and run["status"] == "success" and journal
                    and summary["outcome"] != "preview"
                    and (not summary["sent"] or not summary["editorial_inserted"] or 0 in pending)
                    and all(i - 1 in pending for i in cycles)
                    and all(i == 0 or i in cycles for i in pending)
                    and all(not row["sent"] or i in pending for i, row in cycles.items()))
    return dict(run_id=run["run_id"], status=run["status"],
                observed_sent=observed if summary or cycles else None,
                reconciled_sent=observed if complete else None,
                last_pending_in_scope=pending[max(pending)] if pending else None,
                live_queue_size=None, retry_authorized=False,
                **{k: journal.get(k) for k in sorted(FIELDS[JOURNAL])})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    args = parser.parse_args()
    try:
        with open(args.input, "rb") as stream:
            raw = stream.read(262145)
        require(len(raw) <= 262144)
        runs = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_pairs)
        require(isinstance(runs, list) and 1 <= len(runs) <= 200)
        results = [report(run) for run in runs]
        require(len({r["run_id"] for r in results}) == len(results))
    except (OSError, ValueError, TypeError, RecursionError):
        print("Invalid private evidence. Check run IDs, counts and steps.", file=sys.stderr)
        return 2
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

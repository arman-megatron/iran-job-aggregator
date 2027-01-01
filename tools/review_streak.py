"""Audit consecutive private reviews. Only an operator may flag a technical cause."""
import argparse
import json
from datetime import datetime, UTC
from pathlib import Path
from tools.source_attempt_audit import audit_attempts
from tools.source_coverage import _unique_keys


def evaluate(records):
    if not isinstance(records, list) or not 1 <= len(records) <= 100:
        raise ValueError("Provide 1 to 100 consecutive reviews.")
    last = None
    streak = 0
    notified = False
    output = []
    for item in records:
        when = datetime.fromisoformat(item["at"])
        if (when.utcoffset() is None or when.astimezone(UTC).date().isoformat() != item["review"]["utc_date"]
                or (last and when <= last)):
            raise ValueError("Review timestamps must be ordered and match the UTC day.")
        last = when
        audit = audit_attempts(item["review"], item["attempts"])
        methods = item["methods"]
        if (methods.keys() != audit["sources"].keys() or
                set(methods.values()) - {"reader", "browser", "search", "unknown", "reader_then_browser"}):
            raise ValueError("Specify access method per source.")
        technical = item["technical_or_undated"]
        owner = item["owner_needed"]
        if type(technical) is not bool or type(owner) is not bool:
            raise ValueError("Explicit operator decisions required.")
        evidence = any(r["status"] == "blocked" or r["attempted_not_reviewed"]
                       or r["rejected"].get("date_unknown") or r["rejected"].get("inaccessible")
                       for r in audit["sources"].values())
        if technical and (audit["verified"] or not evidence):
            raise ValueError("Unsubstantiated technical zero.")
        streak = streak + 1 if technical else 0
        if not streak:
            notified = False
        alert = owner and streak >= 2 and not notified
        notified |= alert
        for key, row in audit["sources"].items():
            row["method"] = methods[key]
        output.append(dict(audit, at=item["at"], consecutive=streak, escalate=alert))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    with args.input.open("rb") as stream:
        raw = stream.read(1048577)
    if len(raw) > 1048576:
        parser.error("Input too large.")
    print(json.dumps(evaluate(json.loads(raw, object_pairs_hook=_unique_keys)), indent=2))

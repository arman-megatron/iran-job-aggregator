"""Private offline calibration of editorial gate decisions; no publication authority.

Keep four separate sheets: policy output, two independently completed reviewer
sheets, and an explicit adjudication sheet completed against original evidence.
Missing adjudication is not silently resolved by reviewer agreement. An
adjudicated hold is a valid three-way decision but not known binary eligibility.
Only opaque case IDs and decisions enter this tool; the report contains counts,
not cases, evidence or contacts. The tool cannot prove actual independence,
source evidence, sampling representativeness, or correct adjudication.
"""

import argparse
import json
from pathlib import Path
import re

DECISIONS = ("rejected", "hold", "ready_for_editor")
SCHEMA = 1
MAX_CASES = 100
MIN_PROTOCOL_SAMPLE = 50
MAX_BYTES = 32768


def template(count):
    """Blank label sheet. Complete each independent copy separately."""
    if type(count) is not int or not 1 <= count <= MAX_CASES:
        raise ValueError("Invalid case count")
    return {"decision_schema": SCHEMA, "cases": [
        {"case_id": f"J{n:03}", "decision": None}
        for n in range(1, count + 1)
    ]}


def _labels(sheet, *, require_complete=False):
    if (not isinstance(sheet, dict) or set(sheet) != {"decision_schema", "cases"}
            or type(sheet["decision_schema"]) is not int
            or sheet["decision_schema"] != SCHEMA):
        raise ValueError("Invalid label schema")
    rows = sheet["cases"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_CASES:
        raise ValueError("Invalid sample size")
    labels = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"case_id", "decision"}:
            raise ValueError("Only opaque ID and decision are allowed")
        case, decision = row["case_id"], row["decision"]
        if (not isinstance(case, str) or not re.fullmatch(r"J[0-9]{3}", case)
                or not 1 <= int(case[1:]) <= MAX_CASES or case in labels
                or (decision is not None and decision not in DECISIONS)
                or (require_complete and decision is None)):
            raise ValueError("Invalid or repeated case ID or decision")
        labels[case] = decision
    return labels


def _fraction(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "rate": numerator / denominator if denominator else None}


def calibrate(policy, first, second, adjudication):
    """Compare frozen policy labels against *explicitly adjudicated* decisions.

    A policy hold counts as not ready. A final hold is excluded from binary
    false-positive/negative counts. Both reviewers must have supplied labels
    before adjudication, including if they disagree. No decision or threshold
    is changed by this function.
    """
    p = _labels(policy, require_complete=True)
    a, b, truth = (_labels(sheet) for sheet in (first, second, adjudication))
    if any(set(p) != set(labels) for labels in (a, b, truth)):
        raise ValueError("Case IDs must match across all four sheets")
    matrix = {actual: dict.fromkeys(DECISIONS, 0) for actual in DECISIONS}
    paired = agreed = adjudicated = unresolved_policy_ready = 0
    for case, predicted in p.items():
        independent_pair = a[case] is not None and b[case] is not None
        paired += independent_pair
        agreed += independent_pair and a[case] == b[case]
        actual = truth[case]
        if actual is None:
            unresolved_policy_ready += predicted == "ready_for_editor"
            continue
        if not independent_pair:
            raise ValueError("Adjudication requires two completed reviewer labels")
        matrix[actual][predicted] += 1
        adjudicated += 1
    ready = matrix["ready_for_editor"]
    rejected = matrix["rejected"]
    tp = ready["ready_for_editor"]
    fp = rejected["ready_for_editor"]
    fn = ready["rejected"] + ready["hold"]
    tn = rejected["rejected"] + rejected["hold"]
    binary = tp + fp + fn + tn
    exact = sum(matrix[value][value] for value in DECISIONS)
    return {
        "decision_schema": SCHEMA,
        "sample_cases": len(p),
        "both_reviewers_labeled": paired,
        "reviewer_agreement": _fraction(agreed, paired),
        "reviewer_disagreement_cases": paired - agreed,
        "explicitly_adjudicated_cases": adjudicated,
        "unadjudicated_cases": len(p) - adjudicated,
        "adjudicated_hold_cases": sum(matrix["hold"].values()),
        "three_way_decision_matrix": matrix,
        "three_way_exact_agreement": _fraction(exact, adjudicated),
        "binary_eligibility_cases": binary,
        "binary_excluded_cases": len(p) - binary,
        "true_positive_ready": tp,
        "false_positive_ready": fp,
        "false_negative_not_ready": fn,
        "false_negative_rejected": ready["rejected"],
        "false_negative_held": ready["hold"],
        "true_negative_not_ready": tn,
        "false_negative_rate": _fraction(fn, tp + fn),
        "false_positive_rate": _fraction(fp, tn + fp),
        "ready_precision": _fraction(tp, tp + fp),
        "policy_ready_on_adjudicated_hold": matrix["hold"]["ready_for_editor"],
        "policy_ready_on_unadjudicated": unresolved_policy_ready,
        "protocol_target_cases": MIN_PROTOCOL_SAMPLE,
        "binary_sample_target_met": binary >= MIN_PROTOCOL_SAMPLE,
        "reviewer_independence_proven": False,
        "source_evidence_verified": False,
        "sample_representative_proven": False,
        "threshold_changes_authorized": False,
        "publication_approval": False,
    }


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated JSON key")
        result[key] = value
    return result


def _read(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized label sheet")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_pairs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    blank = sub.add_parser("template", help="Print blank private label sheet")
    blank.add_argument("--count", type=int, default=MIN_PROTOCOL_SAMPLE)
    compare = sub.add_parser("compare", help="Print counts from four private label sheets")
    for key in ("policy", "first", "second", "adjudication"):
        compare.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "template":
            result = template(args.count)
        else:
            paths = [getattr(args, key).resolve()
                     for key in ("policy", "first", "second", "adjudication")]
            if len(set(paths)) != len(paths):
                raise ValueError("Use separate private sheets")
            result = calibrate(*(_read(path) for path in paths))
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, UnicodeError, RecursionError):
        parser.exit(1, "Invalid or incomplete private calibration sheets. No report created.\n")


if __name__ == "__main__":
    main()

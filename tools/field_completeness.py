"""Count field disclosure in a private editorial batch, without exposing values."""
import argparse
import json
from pathlib import Path

from collectors.editorial_quality import EditorialRecord, _known, _unique_pairs

MAX_RECORDS = 10
MAX_BYTES = 128 * 1024
# Fixed optional, non-contact card fields only. Identity is already required by
# the v1 validator; contacts and metadata are not useful completeness measures.
FIELDS = (
    "location", "work", "salary", "experience", "skills", "duties",
    "benefits", "deadline",
)


def _reject_constant(_value):
    raise ValueError("Non-standard JSON value")


def load_private_batch(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Batch exceeds byte limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                      parse_constant=_reject_constant)


def completeness_report(items):
    """Return counts, with invalid records excluded from field denominators.

    A row means a supplied observation, not a distinct vacancy or employer.
    'Declared' follows the existing review policy's known-value heuristic;
    it is not evidence that the source is trustworthy or currently reachable.
    """
    if not isinstance(items, list) or len(items) > MAX_RECORDS:
        raise ValueError("Invalid editorial batch size")
    counters = {
        field: {"declared": 0, "omitted": 0, "unknown_placeholder": 0}
        for field in FIELDS
    }
    valid = invalid = all_declared = 0
    for item in items:
        try:
            record = EditorialRecord.from_item(item)
        except (ValueError, TypeError):
            invalid += 1
            continue
        valid += 1
        complete = True
        for field in FIELDS:
            if field not in record.card:
                state = "omitted"
            elif _known(record.card[field]):
                state = "declared"
            else:
                state = "unknown_placeholder"
            counters[field][state] += 1
            complete &= state == "declared"
        all_declared += int(complete)
    return {
        "schema_version": 1,
        "scope": "provided_editorial_batch_only",
        "population": {
            "input_records": len(items),
            "structurally_valid_records": valid,
            "structurally_invalid_records": invalid,
        },
        "fields": [
            {
                "field": field,
                "denominator": valid,
                **counters[field],
                "unknown": counters[field]["omitted"] + counters[field]["unknown_placeholder"],
                "declared_fraction": counters[field]["declared"] / valid if valid else None,
            }
            for field in FIELDS
        ],
        "records_all_target_fields_declared": all_declared,
        "records_with_at_least_one_unknown": valid - all_declared,
        "distinct_vacancies_inferred": False,
        "live_source_verified": False,
        "publication_approved": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--batch", required=True, type=Path,
                        help="Private JSON list using the v1 editorial contract")
    args = parser.parse_args(argv)
    try:
        report = completeness_report(load_private_batch(args.batch))
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError):
        parser.exit(1, "Field completeness report failed; review private batch format.\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

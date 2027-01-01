"""Plan private taxonomy and disclosure reviews from ordered editorial batches."""
import argparse
from collections import Counter
import json
from statistics import median

from collectors.editorial_quality import EditorialRecord, possible_duplicate, transparency
from tools.field_completeness import load_private_batch, MAX_RECORDS
from tools.taxonomy_review import template, TARGET_SAMPLES


def pool(batches):
    """Newest first. IDs are local batch/row positions. Keep the order frozen."""
    if not isinstance(batches, list) or not 1 <= len(batches) <= 50:
        raise ValueError("Supply 1 to 50 batches")
    records, positions = {}, {}
    repeats = 0
    for b, batch in enumerate(batches, 1):
        if not isinstance(batch, list) or len(batch) > MAX_RECORDS:
            raise ValueError("Invalid batch")
        for r, item in enumerate(batch, 1):
            record = EditorialRecord.from_item(item)
            key = record.source_key
            if key in records:
                repeats += 1
                if record.verified > records[key].verified:
                    raise ValueError("Place newer records first")
                if record.verified == records[key].verified and record != records[key]:
                    raise ValueError("Conflicting same-day record")
                continue
            records[key] = record
            positions[key] = [b, r]
    held, pairs = set(), []
    prior = []
    for key, record in records.items():
        for other in prior:
            if possible_duplicate(record, other):
                held.update((key, other.source_key))
                pairs.append([positions[other.source_key], positions[key]])
        prior.append(record)
    sample = [k for k in records if k not in held]
    scores = [transparency(records[k].card) for k in sample]
    missing = Counter(field for result in scores for field in result["missing"])
    ids = {f"J{i:03}": positions[k] for i, k in enumerate(sample, 1)}
    return dict(distinct_source_keys=len(records), repeated_keys=repeats,
                held_records=len(held), possible_repost_pairs=pairs,
                sample_size=len(sample), shortfall=max(0, TARGET_SAMPLES-len(sample)),
                sample_positions=ids, missing_fields=dict(sorted(missing.items())),
                median_score=median(s["score"] for s in scores) if scores else None,
                calibration_complete=False, publication_authorized=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batches", nargs="+")
    parser.add_argument("--blank-labels", action="store_true")
    args = parser.parse_args()
    try:
        if len(args.batches) > 50:
            raise ValueError
        result = pool([load_private_batch(path) for path in args.batches])
        if args.blank_labels:
            result = template(result["sample_size"])
    except (ValueError, KeyError, TypeError, OSError, RecursionError):
        parser.exit(2, "Check private inputs, conflicts, sample size and order.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

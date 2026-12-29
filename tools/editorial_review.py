"""Inspect a reviewed editorial batch offline; no collection or publication."""
import argparse
import json
from pathlib import Path

BATCH = Path(__file__).resolve().parents[1] / "editorial" / "batch.json"
from collectors.editorial_quality import EditorialRecord, load_items, review


def inspect_batch(path, history_paths=()):
    records = [EditorialRecord.from_item(item) for item in load_items(path)]
    history = [EditorialRecord.from_item(item) for p in history_paths for item in load_items(p)]
    return [review(record, history + records[:i] + records[i+1:])
            for i, record in enumerate(records)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, default=BATCH)
    parser.add_argument("--history", action="append", type=Path, default=[])
    args = parser.parse_args()
    try:
        results = inspect_batch(args.batch, args.history)
    except (OSError, ValueError):
        parser.exit(1, "Invalid or inaccessible editorial batch/history.\n")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

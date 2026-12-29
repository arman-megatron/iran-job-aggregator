"""Offline batch inventory: python -m tools.source_coverage (from repo root)."""
import json
from pathlib import Path

from collectors.listing_links import TELEGRAM_CHANNELS, listing_link

BATCH = Path(__file__).resolve().parents[1] / "editorial" / "batch.json"


def coverage(items):
    """Count unique allowed source links, independent of publication status."""
    if not isinstance(items, list) or len(items) > 10:
        raise ValueError("Invalid editorial batch size")
    counts = {"jobinja": 0, "linkedin:post": 0}
    counts.update({f"telegram:{name}": 0 for name in sorted(TELEGRAM_CHANNELS)})
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Expected editorial object")
        key, _, _ = listing_link(item.get("link"))
        source = key.rsplit(":", 1)[0]
        if source not in counts:
            raise ValueError("Source outside editorial scope")
        if key not in seen:
            counts[source] += 1
            seen.add(key)
    return counts


def main():
    try:
        counts = coverage(json.loads(BATCH.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        raise SystemExit("Cannot read batch or unsupported editorial link") from None
    print("Batch inventory only. Source checks and publication status are unknown.")
    for source, count in counts.items():
        print(f"{source}: {count} unique links" if count else f"{source}: absent from batch")


if __name__ == "__main__":
    main()

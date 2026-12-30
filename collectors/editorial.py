"""Import bounded, reviewed summaries through the existing production journal."""
from pathlib import Path
from collectors.listing_links import parse_curated_links
from collectors.editorial_quality import EditorialRecord, load_items, utc_today
from publishers.production import eligible_for_publication
from publishers.cards import public_message

BATCH = Path(__file__).resolve().parents[1] / "editorial" / "batch.json"


def collect_batch(intake, path=BATCH, today=None, *, diagnostics=None):
    """Load verified current-UTC-day rows; optionally report count-only dispositions.

    Diagnostics are committed to the caller only if the entire batch is valid.
    A stale verification and an explicitly expired deadline are distinct; neither
    implies that the original source was accessed or checked in this cycle.
    """
    today = today or utc_today()
    items = load_items(path)
    jobs = []
    seen = set()
    counts = {"editorial_batch_total": len(items), "editorial_stale_review": 0,
              "editorial_deadline_expired": 0}
    for item in items:
        record = EditorialRecord.from_item(item)
        status = record.effective_status(today)
        if status == "future_verification":
            raise ValueError("Invalid verification date")
        lines = ["Publish: yes", "Link: " + item["link"]]
        lines.extend(f"{k}: {v}" for k, v in item.items()
                     if k not in ("link", "verified", "valid_until"))
        job, = parse_curated_links({"chat": {"id": intake}, "text": "\n".join(lines)})
        if len(job) != 9 or job[1] in seen:
            raise ValueError("Missing details or repeated listing")
        seen.add(job[1])
        row = (0, *job[2:6], job[0], *job[6:])
        if not eligible_for_publication(row) or len(public_message(row).encode("utf-16-le")) > 8000:
            raise ValueError("Invalid public vacancy")
        if status == "current_review":
            jobs.append((*job[:5], record.verified.isoformat(), *job[6:]))
        elif status == "stale_verification":
            counts["editorial_stale_review"] += 1
        elif status == "expired":
            counts["editorial_deadline_expired"] += 1
    if diagnostics is not None:
        diagnostics.update(counts)
    return jobs

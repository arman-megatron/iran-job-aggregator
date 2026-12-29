"""Import bounded, reviewed summaries through the existing production journal."""
from pathlib import Path
from collectors.listing_links import parse_curated_links
from collectors.editorial_quality import EditorialRecord, load_items, utc_today
from publishers.production import eligible_for_publication
from publishers.cards import public_message

BATCH = Path(__file__).resolve().parents[1] / "editorial" / "batch.json"


def collect_batch(intake, path=BATCH, today=None):
    today = today or utc_today()
    items = load_items(path)
    jobs = []
    seen = set()
    for item in items:
        record = EditorialRecord.from_item(item)
        if record.effective_status(today) == "future_verification":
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
        if record.effective_status(today) == "current_review":
            jobs.append((*job[:5], record.verified.isoformat(), *job[6:]))
    return jobs

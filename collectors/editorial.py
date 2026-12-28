"""Import bounded, reviewed summaries through the existing production journal."""
import json
from datetime import date
from pathlib import Path
from collectors.listing_links import parse_curated_links
from publishers.production import eligible_for_publication
from publishers.cards import public_message

BATCH = Path(__file__).resolve().parents[1] / "editorial" / "batch.json"


def collect_batch(intake, path=BATCH, today=None):
    today = today or date.today()
    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list) or len(items) > 10:
        raise ValueError("Invalid editorial batch size")
    jobs = []
    seen = set()
    for item in items:
        if not isinstance(item, dict) or not all(
                isinstance(v, str) and v.splitlines() == [v] for v in item.values()):
            raise ValueError("Invalid editorial fields")
        verified = date.fromisoformat(item["verified"])
        until = date.fromisoformat(item.get("valid_until", "9999-12-31"))
        if verified > today or until < verified:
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
        if today == verified and today <= until:
            jobs.append((*job[:5], verified.isoformat(), *job[6:]))
    return jobs

"""Bounded event-driven scheduling for freshly imported editorial inventory."""
import json
import time
from datetime import UTC, datetime

from storage.database import get_pending_jobs
from storage.publication import require_no_uncertain_publication
from publishers.telegram import PUBLIC_MIN_GAP_MINUTES, format_job, publish_jobs
from publishers.production import eligible_for_publication


def _today():
    return datetime.now(UTC).date().isoformat()


def remaining(intake, db_path, identities):
    rows = get_pending_jobs(db_path, "curated-link", {intake})
    return [row for row in rows
            if (row[0], row[7]) in identities and eligible_for_publication(row)
            and len(format_job(row, True).encode("utf-16-le")) <= 8000]


def drain(intake, db_path, candidates, batch):
    """Only invoked after a successful initial cycle. Never retry a failed send."""
    day = _today()
    urls = {item[7] for item in batch if item[5] == day}
    identities = {(row[0], row[7]) for row in candidates
                  if row[5] == "curated-link" and row[7] in urls}
    if not identities:
        return
    for step in range(3):
        require_no_uncertain_publication(db_path)
        ready = remaining(intake, db_path, identities)
        print(json.dumps({"event": "editorial_pending_snapshot",
                          "pending_in_scope": len(ready), "step": step}), flush=True)
        if not ready or step == 2 or _today() != day:
            return
        time.sleep(60 * PUBLIC_MIN_GAP_MINUTES + 5)
        if _today() != day:
            return
        require_no_uncertain_publication(db_path)
        ready = remaining(intake, db_path, identities)
        if not ready:
            return
        # The production destination, transactional gap and global claim guard
        # are checked again by the normal publisher for each distinct cycle.
        count = publish_jobs(ready[:1], db_path, production=True)
        print(json.dumps({"event": "paced_editorial_cycle", "sent": count,
                          "eligible_before": len(ready), "step": step + 1}), flush=True)
        if count != 1:
            return
        identities.discard((ready[0][0], ready[0][7]))

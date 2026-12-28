import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from collectors.editorial import BATCH, collect_batch
from storage.database import initialize_database, ingest_jobs, get_pending_jobs
from publishers.cards import public_message


class Editorial(unittest.TestCase):
    def test_current_batch(self):
        collect_batch(-1)

    def test_replay_and_expiry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.json"
            db = str(Path(tmp) / "jobs.db")
            initialize_database(db)
            data = dict(verified=date.today().isoformat(), link="https://t.me/ce_job/456",
                        company="Acme", title="Analyst", skills="Excel | SQL", work="Remote")
            path.write_text(json.dumps([data]))
            jobs = collect_batch(-1, path)
            self.assertEqual(ingest_jobs(jobs, db)["inserted"], 1)
            self.assertEqual(ingest_jobs(jobs, db)["duplicate"], 1)
            row, = get_pending_jobs(db, "curated-link", {-1})
            self.assertIn("• SQL", public_message(row))
            self.assertEqual(collect_batch(-1, path, date.today()+timedelta(days=1)), [])
            for bad in ([data, data], [{**data, "skills": "x\nTitle: bad"}], [{"link":data["link"],"verified":data["verified"]}]):
                path.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    collect_batch(-1, path)

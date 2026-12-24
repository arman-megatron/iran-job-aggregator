import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from collectors.demo import collect_demo_jobs
from storage.database import (
    initialize_database,
    ingest_jobs,
    get_pending_jobs,
    mark_published
)


class TestJobPipeline(unittest.TestCase):

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.db = Path(temp.name) / "test.db"
        initialize_database(self.db)

    def test_ingestion(self):
        stats = ingest_jobs(collect_demo_jobs(), self.db)

        self.assertEqual(stats["inserted"], 1)
        self.assertEqual(stats["duplicate"], 1)
        self.assertEqual(stats["expired"], 1)

    def test_duplicate_prevention(self):
        ingest_jobs(collect_demo_jobs(), self.db)
        stats = ingest_jobs(collect_demo_jobs(), self.db)

        self.assertEqual(stats["inserted"], 0)

    def test_publication_tracking(self):
        ingest_jobs(collect_demo_jobs(), self.db)

        pending = get_pending_jobs(self.db)

        self.assertEqual(len(pending), 1)

        mark_published(pending[0][0], self.db)

        self.assertEqual(len(get_pending_jobs(self.db)), 0)


if __name__ == "__main__":
    unittest.main()
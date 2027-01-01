"""Regression cases for destination-scoped delivery evidence."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import tempfile
import unittest

from publishers.intake_timer import batch_receipts
from storage.database import initialize_database, ingest_jobs
from storage.publication import (claim_publication, complete_publication,
                                 PublicationReviewRequired, unresolved_attempts)


class ReceiptScope(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "test.db"
        initialize_database(self.db)
        self.batch = [("curated-link", f"fixture:{i}", "Example", "Test", "City",
                       date.today().isoformat(), None, f"https://example.org/{i}")
                      for i in range(2)]
        ingest_jobs(self.batch, self.db)
        self.assertTrue(claim_publication(1, -101, self.db))
        complete_publication(1, 123, self.db)

    def test_conflicting_receipt_blocks_next_claim(self):
        self.assertTrue(claim_publication(2, -101, self.db))
        with self.assertRaises(PublicationReviewRequired):
            complete_publication(2, 123, self.db)
        self.assertEqual([x[0] for x in unresolved_attempts(self.db)], [2])
        with self.assertRaises(PublicationReviewRequired):
            claim_publication(1, -101, self.db)

    def test_distinct_channels_can_have_same_message_id(self):
        self.assertTrue(claim_publication(2, -202, self.db))
        complete_publication(2, 123, self.db)
        out = io.StringIO()
        with redirect_stdout(out):
            batch_receipts(self.db, self.batch, destination="-101")
            batch_receipts(self.db, self.batch, destination="-303")
        first, other = map(json.loads, out.getvalue().splitlines())
        self.assertEqual(first["matched_confirmations"], 1)
        self.assertEqual(other["matched_confirmations"], 0)
        self.assertNotIn("-101", out.getvalue())

from unittest import TestCase
from unittest.mock import patch
from publishers import intake_timer as timer
from storage.publication import PublicationReviewRequired

DAY = '2027-01-01'
ROWS = [(i, 'role', 'org', 'city', DAY, 'curated-link', None, str(i)) for i in range(4)]
BATCH = [('curated-link', 'id', 'role', 'org', 'city', DAY, None, str(i)) for i in range(3)]


class IntakeTimerTests(TestCase):
    def setUp(self):
        for name in ('_today', 'get_pending_jobs', 'publish_jobs', 'require_no_uncertain_publication',
                     'format_job', 'eligible_for_publication'):
            setattr(self, name, self.enterContext(patch.object(timer, name)))
        self.sleep = self.enterContext(patch.object(timer.time, 'sleep'))
        self._today.return_value = DAY
        self.get_pending_jobs.return_value = ROWS[1:]
        self.publish_jobs.return_value = 1
        self.format_job.return_value = 'ok'
        self.eligible_for_publication.return_value = True

    def execute(self):
        timer.drain(123, 'test', ROWS, BATCH)

    def test_only_remaining_batch_once_each_even_with_stale_read(self):
        self.execute()
        self.assertEqual([x.args[0] for x in self.publish_jobs.call_args_list],
                         [[ROWS[1]], [ROWS[2]]])
        self.assertEqual([x.args[0] for x in self.sleep.call_args_list], [905, 905])

    def test_midnight(self):
        self._today.side_effect = [DAY, DAY, '2027-01-02']
        self.execute()
        self.publish_jobs.assert_not_called()

    def test_other_consumer(self):
        self.get_pending_jobs.side_effect = [ROWS[1:], ROWS[3:]]
        self.execute()
        self.publish_jobs.assert_not_called()

    def test_pending_claim(self):
        self.require_no_uncertain_publication.side_effect = [None, PublicationReviewRequired()]
        with self.assertRaises(PublicationReviewRequired):
            self.execute()
        self.publish_jobs.assert_not_called()

    def test_zero_stops(self):
        self.publish_jobs.return_value = 0
        self.execute()
        self.publish_jobs.assert_called_once()

    def test_ambiguous_stops(self):
        self.publish_jobs.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.execute()
        self.publish_jobs.assert_called_once()

    def test_no_inventory(self):
        self.get_pending_jobs.return_value = []
        self.execute()
        self.sleep.assert_not_called()


class JournalSnapshotTests(TestCase):
    def test_only_exact_confirmed_rows_and_no_identifiers(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from contextlib import redirect_stdout
        from storage.database import initialize_database, ingest_jobs
        from storage.publication import claim_publication, complete_publication
        import io
        import json
        with TemporaryDirectory() as tmp:
            db = str(Path(tmp) / 'journal.db')
            initialize_database(db)
            batch = [('curated-link', f'private:{n}', 'role', 'org', 'city', '2099-12-31',
                      None, f'https://example.com/{n}') for n in range(2)]
            ingest_jobs(batch, db)
            self.assertTrue(claim_publication(1, -101, db))
            complete_publication(1, 123, db)
            self.assertTrue(claim_publication(2, -101, db))
            out = io.StringIO()
            with redirect_stdout(out):
                timer.batch_receipts(db, batch)
                timer.batch_receipts(db, [(*batch[0][:7], 'different')])
            confirmed, mismatch = map(json.loads, out.getvalue().splitlines())
            self.assertEqual(confirmed['matched_confirmations'], 1)
            self.assertEqual(confirmed['distinct_receipts'], 1)
            self.assertEqual(confirmed['unresolved'], 1)
            self.assertEqual(mismatch['matched_confirmations'], 0)
            self.assertNotIn('private', out.getvalue())

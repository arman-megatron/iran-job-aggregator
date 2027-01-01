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

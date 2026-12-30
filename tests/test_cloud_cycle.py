import json
import io
from contextlib import redirect_stdout
import unittest
from unittest.mock import Mock, patch

import cloud_cycle


CONFIG = {
    "authorized": True,
    "permission_reference": "synthetic permission fixture",
    "directory_url": "https://example.com/careers",
    "detail_path_prefix": "/jobs/",
    "max_jobs": 3,
    "delay_seconds": 3,
}
STATS = {"inserted": 1, "duplicate": 0, "expired": 0}


class TestCloudCycle(unittest.TestCase):
    def test_disabled_default_and_strict_source_limits(self):
        self.assertEqual(cloud_cycle.configured_web_sources(""), [])
        self.assertEqual(len(cloud_cycle.configured_web_sources(json.dumps([CONFIG]))), 1)
        for config in ([{**CONFIG, "authorized": False}], [CONFIG] * 4,
                       [CONFIG, CONFIG], [{**CONFIG, "directory_url": "https://jobvision.ir/jobs"}]):
            with self.subTest(config=config), self.assertRaises(ValueError):
                cloud_cycle.configured_web_sources(json.dumps(config))

    @patch("cloud_cycle.publish_jobs")
    @patch("cloud_cycle.get_pending_jobs", return_value=[(1,)])
    @patch("cloud_cycle.ingest_telegram_source", return_value=STATS)
    @patch("cloud_cycle.initialize_database")
    def test_preview_never_publishes(self, init, intake, pending, publish):
        collector = Mock(source_chat_ids={-1001})
        self.assertEqual(cloud_cycle.run_cycle(collector, [], "test.db"), 0)
        publish.assert_not_called()

    @patch("cloud_cycle.publish_jobs", return_value=20)
    @patch("cloud_cycle.current_web_jobs", return_value=[(1,), (30,)])
    @patch("cloud_cycle.ingest_jobs", return_value=STATS)
    @patch("cloud_cycle.fetch_directory", return_value=([("job",)], 0, 1))
    @patch("cloud_cycle.get_pending_jobs", return_value=[(i,) for i in range(1, 26)])
    @patch("cloud_cycle.ingest_telegram_source", return_value=STATS)
    @patch("cloud_cycle.require_no_uncertain_publication")
    @patch("cloud_cycle.initialize_database")
    def test_combines_sources_caps_publication(self, init, guard, intake, pending,
                                              fetch, ingest, web_pending, publish):
        collector = Mock(source_chat_ids={-1001})
        sources = cloud_cycle.configured_web_sources(json.dumps([CONFIG]))
        self.assertEqual(cloud_cycle.run_cycle(collector, sources, "test.db", True), 0)
        guard.assert_called_once_with("test.db")
        publish.assert_called_once_with([(i,) for i in range(1, 21)], "test.db")

    @patch("cloud_cycle.publish_jobs")
    @patch("cloud_cycle.get_pending_jobs", return_value=[])
    @patch("cloud_cycle.ingest_telegram_source", return_value=STATS)
    @patch("cloud_cycle.require_no_uncertain_publication", side_effect=cloud_cycle.PublicationReviewRequired("uncertain"))
    @patch("cloud_cycle.initialize_database")
    def test_unresolved_attempt_stops_before_intake(self, init, guard, intake, pending, publish):
        with self.assertRaises(cloud_cycle.PublicationReviewRequired):
            cloud_cycle.run_cycle(Mock(), [], "test.db", True)
        intake.assert_not_called()
        publish.assert_not_called()

    @patch("cloud_cycle.publish_jobs", return_value=1)
    @patch("cloud_cycle.fetch_directory", side_effect=RuntimeError("denied"))
    @patch("cloud_cycle.get_pending_jobs", return_value=[(1,)])
    @patch("cloud_cycle.ingest_telegram_source", return_value=STATS)
    @patch("cloud_cycle.require_no_uncertain_publication")
    @patch("cloud_cycle.initialize_database")
    def test_failed_web_source_cannot_publish_its_old_pending(self, init, guard, intake, pending, fetch, publish):
        self.assertEqual(cloud_cycle.run_cycle(Mock(source_chat_ids={-1001}), [Mock()], "test.db", True), 1)
        publish.assert_called_once_with([(1,)], "test.db")

    @patch("cloud_cycle.format_job", return_value="fixture")
    @patch("cloud_cycle.eligible_for_publication", return_value=True)
    @patch("cloud_cycle.publish_jobs")
    @patch("cloud_cycle.ingest_jobs", return_value=STATS)
    @patch("collectors.editorial.collect_batch")
    @patch("cloud_cycle.get_pending_jobs")
    @patch("cloud_cycle.ingest_telegram_source", return_value=STATS)
    @patch("cloud_cycle.require_no_uncertain_publication")
    @patch("cloud_cycle.initialize_database")
    def test_production_cycle_summary(self, init, guard, intake, pending, batch,
                                      ingest, publish, eligible, format_job):
        collector = Mock(source_chat_id=-1001, source_chat_ids={-1001})
        for links, current, sent, send_enabled, outcome in (
                ([], [], 0, True, "no_eligible"),
                ([(1,), (2,)], [(1,)], 1, True, "sent"),
                ([(1,)], [], 0, True, "deferred_or_resolved"),
                ([(1,)], [], 0, False, "preview")):
            with self.subTest(outcome=outcome):
                pending.side_effect = [[], links]
                batch.return_value = current
                publish.return_value = sent
                publish.reset_mock()
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(cloud_cycle.run_cycle(
                        collector, [], "test.db", send_enabled, production=True), 0)
                data, = [json.loads(line) for line in out.getvalue().splitlines()
                         if line.startswith("{")]
                self.assertEqual(data["event"], "production_cycle_summary")
                self.assertEqual(data["editorial_current"], len(current))
                self.assertEqual(data["editorial_inserted"], int(bool(current)))
                self.assertEqual(data["curated_pending"], len(links))
                self.assertEqual(data["eligible"], len(links))
                self.assertEqual(data["sent"], sent)
                self.assertEqual(data["outcome"], outcome)
                self.assertEqual(data["eligible_without_confirmed_send"], len(links) - sent)
                self.assertEqual(data["web_sources_configured"], 0)
                if not send_enabled:
                    publish.assert_not_called()


if __name__ == "__main__":
    unittest.main()

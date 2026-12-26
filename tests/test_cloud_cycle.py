import json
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


if __name__ == "__main__":
    unittest.main()

"""Public launch must never fall back to staging or publish synthetic jobs."""
import os
import unittest
from unittest.mock import patch

from collectors.telegram_channel import TelegramCollector
from publishers.production import production_settings, verify_public_destination, eligible_for_publication
from publishers.telegram import format_job, publish_jobs


ENV = {
    "TELEGRAM_BOT_TOKEN": "fixture",
    "TELEGRAM_SOURCE_CHAT_ID": "-1001",
    "TELEGRAM_CHAT_ID": "-1002",
    "TELEGRAM_PRODUCTION_SOURCE_CHAT_ID": "-1003",
    "TELEGRAM_PRODUCTION_CHAT_ID": "-1004",
    "TELEGRAM_PRODUCTION_USERNAME": "jobs_fixture",
}
JOB = (1, "Analyst", "Employer", "Tehran", "2099-12-31",
       "telegram", "https://careers.employer.invalid/123", None)


@patch.dict(os.environ, ENV, clear=True)
class TestProduction(unittest.TestCase):
    def test_requires_distinct_channels_and_valid_username(self):
        self.assertEqual(production_settings(), (-1003, -1004, "jobs_fixture"))
        for changes in ({"TELEGRAM_PRODUCTION_SOURCE_CHAT_ID": "-1001"},
                        {"TELEGRAM_PRODUCTION_CHAT_ID": "-1002"},
                        {"TELEGRAM_PARTNER_CHAT_IDS": "-1004"},
                        {"TELEGRAM_PRODUCTION_USERNAME": ""}):
            with self.subTest(changes=changes), patch.dict(os.environ, changes):
                with self.assertRaises(SystemExit):
                    production_settings()

    @patch("publishers.production.telegram_request")
    def test_checks_public_identity_and_posting_rights(self, api):
        bot = {"id": 42, "is_bot": True}
        channel = {"id": -1004, "type": "channel", "username": "jobs_fixture"}
        api.side_effect = [bot, channel, {"status": "administrator", "can_post_messages": True}]
        self.assertEqual(verify_public_destination("fixture"), -1004)
        api.side_effect = [bot, {**channel, "username": "wrong"}]
        with self.assertRaises(SystemExit):
            verify_public_destination("fixture")
        api.side_effect = [bot, channel, {"status": "administrator", "can_post_messages": False}]
        with self.assertRaises(SystemExit):
            verify_public_destination("fixture")

    @patch("collectors.telegram_channel.telegram_request")
    def test_production_intake_requires_explicit_approval(self, api):
        base = "Title: Analyst\nCompany: Employer\nCity: Tehran\nDeadline: 2099-12-31\nApply: https://careers.employer.invalid/123"
        api.return_value = [
            {"update_id": i, "channel_post": {"message_id": i, "chat": {"id": chat}, "text": text}}
            for i, chat, text in [(1, -1001, base + "\nPublish: yes"),
                                  (2, -1003, base), (3, -1003, base + "\nPublish: yes")]
        ]
        collector = TelegramCollector.from_environment(quiet=True, production=True)
        batch = collector.collect()
        self.assertEqual(len(batch.jobs), 1)
        self.assertEqual(batch.jobs[0][1], "-1003:3")
        self.assertEqual(batch.skipped, 1)

    def test_public_format_and_synthetic_exclusions(self):
        self.assertTrue(eligible_for_publication(JOB))
        self.assertNotIn("[TEST CHANNEL]", format_job(JOB, True))
        self.assertIn("ارسال رزومه", format_job(JOB, True))
        self.assertIn(JOB[6], format_job(JOB, True))
        for job in (JOB[:5] + ("demo", *JOB[6:]), JOB[:6] + ("https://example.com/1", None),
                    JOB[:6] + (None, None), (1, "SYNTHETIC", *JOB[2:])):
            self.assertFalse(eligible_for_publication(job))

    @patch("publishers.telegram.claim_publication")
    @patch("publishers.telegram.verify_public_destination")
    @patch("publishers.telegram.require_no_uncertain_publication")
    def test_invalid_public_batch_never_claims_or_sends(self, guard, verify, claim):
        with self.assertRaises(SystemExit):
            publish_jobs([JOB[:6] + ("https://example.com/1", None)], "test.db", production=True)
        verify.assert_not_called()
        claim.assert_not_called()

    @patch("publishers.telegram.complete_publication")
    @patch("publishers.telegram.telegram_request", return_value={"message_id": 42})
    @patch("publishers.telegram.claim_publication", return_value=True)
    @patch("publishers.telegram.verify_public_destination", return_value=-1004)
    @patch("publishers.telegram.require_no_uncertain_publication")
    def test_public_sends_only_to_verified_destination(self, guard, verify, claim, api, complete):
        self.assertEqual(publish_jobs([JOB], "test.db", production=True), 1)
        api.assert_called_once_with("fixture", "sendMessage", {"chat_id": -1004, "text": format_job(JOB, True), "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}})
        complete.assert_called_once_with(1, 42, "test.db")

    @patch("publishers.telegram.complete_publication")
    @patch("publishers.telegram.telegram_request", return_value={"message_id": 42})
    @patch("publishers.telegram.claim_publication", return_value=True)
    @patch("publishers.telegram.verify_public_destination", return_value=-1004)
    @patch("publishers.telegram.require_no_uncertain_publication")
    def test_public_sends_only_one_per_cycle(self, guard, verify, claim, api, complete):
        self.assertEqual(publish_jobs([JOB, (2, *JOB[1:])], "test.db", production=True), 1)
        claim.assert_called_once_with(1, -1004, "test.db", min_gap_minutes=15)
        api.assert_called_once()
        complete.assert_called_once()

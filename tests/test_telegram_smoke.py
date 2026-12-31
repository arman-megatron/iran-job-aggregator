import os
import unittest
from unittest.mock import patch

from tools.telegram_smoke import verify_connection, publish_synthetic_test


ENV = {
    "TELEGRAM_BOT_TOKEN": "fake-secret",
    "TELEGRAM_SOURCE_CHAT_ID": "-1001",
    "TELEGRAM_CHAT_ID": "-1002",
}


def responses():
    return [
        {"id": 123, "is_bot": True},
        {"id": -1001, "type": "channel", "title": "Intake"},
        {"status": "administrator"},
        {"id": -1002, "type": "channel", "title": "Iran Job Aggregator - Test"},
        {"status": "administrator", "can_post_messages": True},
        {"url": ""},
    ]


class TestTelegramSmoke(unittest.TestCase):
    @patch.dict(os.environ, ENV, clear=True)
    @patch("tools.telegram_smoke.telegram_request")
    def test_preflight_does_not_read_updates_or_send(self, api):
        replies = responses()
        replies[-1]["pending_update_count"] = 2
        api.side_effect = replies
        self.assertEqual(verify_connection(), 2)
        self.assertEqual([x.args[1] for x in api.call_args_list], [
            "getMe", "getChat", "getChatMember", "getChat", "getChatMember", "getWebhookInfo",
        ])

    @patch.dict(os.environ, {**ENV, "TELEGRAM_CHAT_ID": "-1001"}, clear=True)
    @patch("tools.telegram_smoke.telegram_request")
    def test_reject_same_channels(self, api):
        with self.assertRaises(SystemExit):
            verify_connection()
        api.assert_not_called()

    @patch.dict(os.environ, ENV, clear=True)
    @patch("tools.telegram_smoke.telegram_request")
    def test_public_destination_rejected(self, api):
        data = responses()
        data[3]["username"] = "public_test"
        api.side_effect = data
        with self.assertRaisesRegex(SystemExit, "private"):
            verify_connection()

    @patch.dict(os.environ, ENV, clear=True)
    @patch("tools.telegram_smoke.telegram_request")
    def test_no_posting_permission_rejected(self, api):
        data = responses()
        data[4]["can_post_messages"] = False
        api.side_effect = data
        with self.assertRaisesRegex(SystemExit, "posting permission"):
            verify_connection()

    @patch.dict(os.environ, ENV, clear=True)
    @patch("tools.telegram_smoke.telegram_request")
    def test_active_webhook_rejected(self, api):
        data = responses()
        data[-1]["url"] = "https://example.com/webhook"
        api.side_effect = data
        with self.assertRaisesRegex(SystemExit, "webhook"):
            verify_connection()

    @patch.dict(os.environ, ENV, clear=True)
    @patch("publishers.telegram.telegram_request")
    def test_synthetic_publisher_and_replay(self, api):
        api.side_effect = [
            {"type": "channel", "title": "Iran Job Aggregator - Test"},
            {"message_id": 42},
        ]
        publish_synthetic_test()
        self.assertEqual([x.args[1] for x in api.call_args_list], ["getChat", "sendMessage"])
        self.assertIn("SYNTHETIC TEST", api.call_args_list[1].args[2]["text"])


if __name__ == "__main__":
    unittest.main()

"""Offline regression tests for failure codes visible in cloud logs."""
import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tools.telegram_smoke import verify_connection


BOT = {"id": 42, "is_bot": True}
CHAT = {"id": -1004, "type": "channel", "username": "jobs_fixture"}
ENV = {
    "TELEGRAM_BOT_TOKEN": "fixture_secret",
    "TELEGRAM_SOURCE_CHAT_ID": "-1001",
    "TELEGRAM_CHAT_ID": "-1002",
    "TELEGRAM_PRODUCTION_SOURCE_CHAT_ID": "-1003",
    "TELEGRAM_PRODUCTION_CHAT_ID": "-1004",
    "TELEGRAM_PRODUCTION_USERNAME": "jobs_fixture",
}


@patch.dict(os.environ, ENV, clear=True)
class PreflightDiagnostics(unittest.TestCase):
    def test_public_failure_is_specific_and_redacted(self):
        for replies, expected in (
            ([BOT, SystemExit("Telegram API error: 403")], "PUBLIC_CHAT_API_403"),
            ([BOT, RuntimeError("fixture_secret")], "PUBLIC_CHAT_REQUEST"),
            ([BOT, None], "PUBLIC_CHAT_RESPONSE"),
            ([BOT, dict(CHAT, username="other")], "PUBLIC_IDENTITY"),
            ([BOT, CHAT, SystemExit("fixture_secret")], "PUBLIC_MEMBER_REQUEST"),
            ([BOT, CHAT, {"status": "member"}], "PUBLIC_POST_PERMISSION"),
        ):
            log = io.StringIO()
            with self.subTest(expected=expected), redirect_stdout(log), \
                    patch("tools.telegram_smoke.telegram_request", return_value=BOT), \
                    patch("publishers.production.telegram_request", side_effect=replies), \
                    self.assertRaises(SystemExit) as failure:
                verify_connection(production=True)
            self.assertEqual(log.getvalue().splitlines(), [
                "Bot authentication: OK",
                f"telegram_preflight status=failed code={expected}",
            ])
            self.assertNotIn("fixture_secret", str(failure.exception))

    def test_no_raw_telegram_error_in_log(self):
        log = io.StringIO()
        with redirect_stdout(log), patch("tools.telegram_smoke.telegram_request",
                                         side_effect=SystemExit("Telegram API error: 403 fixture_secret")), \
                self.assertRaises(SystemExit):
            verify_connection()
        self.assertEqual(log.getvalue().strip(), "telegram_preflight status=failed code=AUTH_REQUEST")

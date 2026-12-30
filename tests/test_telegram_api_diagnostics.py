from contextlib import redirect_stdout
import io
import json
import unittest
from unittest.mock import Mock, patch

import requests

from clients.telegram_api import telegram_request


class TestTelegramApiDiagnostics(unittest.TestCase):
    def call_failure(self, body=None, *, status=429, method="sendMessage",
                     request_error=None, json_error=None):
        output = io.StringIO()
        with patch("clients.telegram_api.requests.post") as post:
            if request_error:
                post.side_effect = request_error
            else:
                response = Mock(status_code=status)
                if json_error:
                    response.json.side_effect = json_error
                else:
                    response.json.return_value = body
                post.return_value = response
            with redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
                telegram_request("fixture-token", method, {"chat_id": "fixture-chat"})
            self.assertEqual(post.call_count, 1)
        raw = output.getvalue()
        self.assertNotIn("fixture-", raw)
        self.assertNotIn("fixture-", str(stopped.exception))
        return json.loads(raw), str(stopped.exception)

    def test_numeric_rate_limit_records_hint_but_does_not_retry(self):
        report, error = self.call_failure({
            "ok": False, "error_code": 429, "description": "fixture-secret",
            "parameters": {"retry_after": 15, "other": "fixture-secret"},
        })
        self.assertEqual(error, "Telegram API error: 429")
        self.assertEqual(report, {
            "event": "telegram_api_failure", "operation": "sendMessage",
            "failure": "rate_limited", "http_status": 429, "api_error_code": 429,
            "retry_after_seconds": 15, "delivery_review_required": True,
        })

    def test_rejects_non_numeric_or_unbounded_retry_hints(self):
        for hint in (True, "15", -1, 86_401, {"secret": "fixture-secret"}, 1.5):
            with self.subTest(hint=hint):
                report, error = self.call_failure({
                    "ok": False, "error_code": 429,
                    "parameters": {"retry_after": hint},
                })
                self.assertEqual(error, "Telegram API error: 429")
                self.assertNotIn("retry_after_seconds", report)

    def test_preflight_numeric_error_message_unchanged(self):
        report, error = self.call_failure({
            "ok": False, "error_code": 403, "description": "fixture-secret",
            "parameters": {"retry_after": 15},
        }, status=403, method="getChat")
        self.assertEqual(error, "Telegram API error: 403")
        self.assertEqual(report["operation"], "getChat")
        self.assertEqual(report["api_error_code"], 403)
        self.assertNotIn("delivery_review_required", report)
        self.assertNotIn("retry_after_seconds", report)

    def test_malformed_and_opaque_errors_do_not_leak(self):
        report, error = self.call_failure({
            "ok": False, "error_code": "fixture-secret",
        }, status="fixture-secret", method="fixture-secret")
        self.assertEqual(error, "Telegram API error: None")
        self.assertEqual(report, {
            "event": "telegram_api_failure", "operation": "other",
            "failure": "api_rejected",
        })
        for malformed in (["fixture-secret"], {"ok": "fixture-secret"},
                          {"ok": True}):
            report, error = self.call_failure(malformed)
            self.assertEqual(error, "Telegram connection failed.")
            self.assertEqual(report["failure"], "invalid_response")
            self.assertTrue(report["delivery_review_required"])

    def test_request_or_parse_failure_logs_only_fixed_fields(self):
        report, error = self.call_failure(request_error=requests.Timeout("fixture-secret"))
        self.assertEqual(error, "Telegram connection failed.")
        self.assertEqual(report["failure"], "request_failed")
        self.assertTrue(report["delivery_review_required"])
        report, error = self.call_failure(json_error=ValueError("fixture-secret"))
        self.assertEqual(error, "Telegram connection failed.")
        self.assertEqual(report["failure"], "invalid_json")
        self.assertEqual(report["http_status"], 429)
        self.assertNotIn("retry_after_seconds", report)

    def test_success_unchanged_without_failure_event(self):
        output = io.StringIO()
        with patch("clients.telegram_api.requests.post") as post, redirect_stdout(output):
            post.return_value.json.return_value = {"ok": True, "result": {"message_id": 12}}
            self.assertEqual(telegram_request("fixture-token", "sendMessage", {}),
                             {"message_id": 12})
            post.assert_called_once()
        self.assertEqual(output.getvalue(), "")

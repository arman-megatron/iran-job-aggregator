import json
import unittest
from unittest.mock import MagicMock, patch

from tools.browser_capability import _inspect_renderer, _report


class BrowserCapabilityTests(unittest.TestCase):
    def setUp(self):
        self.factory = MagicMock()
        self.chromium = self.factory.return_value.__enter__.return_value.chromium
        self.chromium.executable_path = "/nonexistent/playwright/chromium"
        self.browser = self.chromium.launch.return_value
        self.context = self.browser.new_context.return_value
        self.page = self.context.new_page.return_value
        self.page.locator.return_value.all_text_contents.return_value = [
            json.dumps({
                "@type": "JobPosting",
                "title": "Junior Data Analyst",
                "hiringOrganization": {"name": "Example Company"},
                "jobLocation": {"address": {"addressLocality": "Tehran"}},
                "validThrough": "2027-12-31",
            })
        ]

    def probe(self, system=False, binary="/usr/bin/chromium"):
        return _inspect_renderer(
            self.factory, system, binary, _report(system, binary)
        )

    def test_default_launch_and_render_is_offline(self):
        report = self.probe()
        self.assertEqual(report["renderer_status"], "ready")
        self.assertTrue(report["playwright_importable"])
        self.assertFalse(report["playwright_executable_present"])
        self.assertEqual(report["synthetic_jobs_extracted"], 1)
        self.assertFalse(report["live_source_access_tested"])
        self.assertFalse(report["source_permission_verified"])
        self.chromium.launch.assert_called_once_with(headless=True, timeout=10000)
        self.browser.new_context.assert_called_once_with(service_workers="block")
        self.assertEqual(self.context.route.call_args.args[0], "**/*")
        route = MagicMock()
        self.context.route.call_args.args[1](route)
        route.abort.assert_called_once_with()
        self.page.goto.assert_not_called()
        self.browser.close.assert_called_once_with()

    def test_default_launch_failure_no_silent_fallback(self):
        self.chromium.launch.side_effect = RuntimeError("missing bundle")
        result = self.probe()
        self.assertEqual(result["renderer_status"], "launch_failed")
        self.assertEqual(result["synthetic_jobs_extracted"], 0)
        self.assertTrue(result["system_chromium_found"])
        self.chromium.launch.assert_called_once_with(headless=True, timeout=10000)

    def test_explicit_system_launch(self):
        result = self.probe(system=True)
        self.assertEqual(result["requested_runtime"], "system")
        self.assertEqual(result["renderer_status"], "ready")
        self.chromium.launch.assert_called_once_with(
            headless=True, timeout=10000, executable_path="/usr/bin/chromium"
        )

    def test_missing_system_does_not_launch(self):
        result = self.probe(system=True, binary=None)
        self.assertEqual(result["renderer_status"], "system_executable_unavailable")
        self.chromium.launch.assert_not_called()

    def test_render_failure_closes_browser(self):
        self.page.wait_for_function.side_effect = RuntimeError("timeout")
        result = self.probe()
        self.assertEqual(result["renderer_status"], "render_failed")
        self.browser.close.assert_called_once_with()

    def test_missing_demo_metadata_not_ready(self):
        self.page.locator.return_value.all_text_contents.return_value = []
        result = self.probe()
        self.assertEqual(result["renderer_status"], "unexpected_demo_result")
        self.assertEqual(result["synthetic_jobs_extracted"], 0)

    def test_missing_package(self):
        from tools.browser_capability import diagnose
        with patch.dict("sys.modules", {"playwright.sync_api": None}):
            result = diagnose()
        self.assertFalse(result["playwright_importable"])
        self.assertEqual(result["renderer_status"], "package_unavailable")


if __name__ == "__main__":
    unittest.main()

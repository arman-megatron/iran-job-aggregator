"""Diagnose an offline Playwright renderer. No remote URL input or navigation."""

import argparse
import json
from pathlib import Path
import shutil

from collectors.web_page import DEMO_HTML, extract_jobs


def _system_chromium():
    return shutil.which("chromium") or shutil.which("chromium-browser")


def _report(use_system, system_path):
    return {
        "requested_runtime": "system" if use_system else "playwright",
        "playwright_importable": False,
        "system_chromium_found": bool(system_path),
        "playwright_executable_present": None,
        "renderer_status": "package_unavailable",
        "synthetic_jobs_extracted": 0,
        "live_source_access_tested": False,
        "source_permission_verified": False,
    }


def _inspect_renderer(playwright_factory, use_system, system_path, report):
    report["playwright_importable"] = True
    report["renderer_status"] = "launch_failed"
    try:
        with playwright_factory() as playwright:
            chromium = playwright.chromium
            # This path is informational: headless mode may use a different
            # bundled executable. Only the actual launch establishes readiness.
            report["playwright_executable_present"] = Path(
                chromium.executable_path
            ).is_file()
            if use_system and not system_path:
                report["renderer_status"] = "system_executable_unavailable"
                return report

            options = {"headless": True, "timeout": 10000}
            if use_system:
                options["executable_path"] = system_path

            # Never silently fall back to another runtime after a failed launch.
            browser = chromium.launch(**options)
            report["renderer_status"] = "render_failed"
            try:
                context = browser.new_context(service_workers="block")
                # The page is self-contained. Abort all routed requests, even
                # if a later change introduced an external subresource.
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                page.set_content(DEMO_HTML, timeout=10000)
                page.wait_for_function(
                    """() => Array.from(
                        document.querySelectorAll('script[type="application/ld+json"]')
                    ).some(script => script.textContent.includes('JobPosting'))""",
                    timeout=10000,
                )
                scripts = page.locator(
                    'script[type="application/ld+json"]'
                ).all_text_contents()
                jobs = extract_jobs(scripts, None)
                report["synthetic_jobs_extracted"] = len(jobs)
                expected = {
                    "title": "Junior Data Analyst",
                    "company": "Example Company",
                    "city": "Tehran",
                    "deadline": "2027-12-31",
                    "source_url": None,
                }
                report["renderer_status"] = (
                    "ready" if jobs == [expected] else "unexpected_demo_result"
                )
            finally:
                browser.close()
    except Exception:
        # Keep the report count-only: browser exceptions can contain paths and
        # environment details. Never convert a launch/render failure into a
        # successful result.
        if report["renderer_status"] == "ready":
            report["renderer_status"] = "render_failed"
    return report


def diagnose(use_system=False):
    """Run one synthetic offline probe with the requested runtime.

    Default tests the same Playwright launch path used by web_page.py.
    --system is an independent explicit diagnostic, not a production fallback.
    """
    system_path = _system_chromium()
    report = _report(use_system, system_path)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return report
    return _inspect_renderer(sync_playwright, use_system, system_path, report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--system", action="store_true",
        help="Explicitly probe a system-installed Chromium for the local demo.",
    )
    args = parser.parse_args(argv)
    result = diagnose(args.system)
    print(json.dumps(result, indent=2))
    return 0 if result["renderer_status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())

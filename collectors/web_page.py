"""Preview structured job metadata from a page rendered by Playwright."""

import argparse
import json
from urllib.parse import urlparse


DEMO_HTML = """<!doctype html>
<html lang="en"><head><title>Synthetic Job Posting</title></head>
<body><h1>Example Company careers</h1>
<script>
setTimeout(() => {
    const data = {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": "Junior Data Analyst",
        "hiringOrganization": {"@type": "Organization", "name": "Example Company"},
        "jobLocation": {"@type": "Place", "address": {"addressLocality": "Tehran"}},
        "validThrough": "2027-12-31"
    };
    const tag = document.createElement("script");
    tag.type = "application/ld+json";
    tag.textContent = JSON.stringify(data);
    document.head.appendChild(tag);
}, 500);
</script></body></html>"""


def job_nodes(value):
    """Find JobPosting objects in JSON-LD arrays and graphs."""
    if isinstance(value, list):
        for item in value:
            yield from job_nodes(item)
    elif isinstance(value, dict):
        types = value.get("@type", [])
        if isinstance(types, str):
            types = [types]
        if isinstance(types, list) and any(
            t in ("JobPosting", "https://schema.org/JobPosting",
                  "http://schema.org/JobPosting") for t in types
        ):
            yield value
        for item in value.values():
            if isinstance(item, (dict, list)):
                yield from job_nodes(item)


def string_value(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def normalize_preview(job, page_url):
    organization = job.get("hiringOrganization")
    locations = job.get("jobLocation", [])
    if isinstance(locations, dict):
        locations = [locations]
    cities = []
    if isinstance(locations, list):
        for location in locations:
            address = location.get("address") if isinstance(location, dict) else None
            if isinstance(address, dict):
                city = string_value(address.get("addressLocality"))
                if city and city not in cities:
                    cities.append(city)
    return {
        "title": string_value(job.get("title")),
        "company": string_value(organization.get("name")) if isinstance(organization, dict) else None,
        "city": ", ".join(cities) if cities else None,
        "deadline": string_value(job.get("validThrough")),
        "source_url": page_url,
    }


def extract_jobs(scripts, page_url):
    """Parse metadata only; missing fields remain null."""
    jobs = []
    for script in scripts:
        try:
            data = json.loads(script)
        except (ValueError, TypeError):
            continue
        for job in job_nodes(data):
            preview = normalize_preview(job, page_url)
            if preview not in jobs:
                jobs.append(preview)
    return jobs


def validate_page_url(url):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Provide an HTTP(S) job-detail page URL.")
    if parsed.username or parsed.password:
        raise ValueError("URLs with login credentials are not supported.")
    return url


def inspect_page(url=None, headed=False, timeout_ms=10000):
    # Lazy import keeps the existing core pipeline independent of Playwright.
    from playwright.sync_api import sync_playwright, TimeoutError

    if url is not None:
        validate_page_url(url)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not headed)
        try:
            page = browser.new_page()
            if url is None:
                page.set_content(DEMO_HTML)
                page_url = None
            else:
                response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
                if response is None or response.status >= 400:
                    status = response.status if response else "unknown"
                    raise RuntimeError(f"Page access failed (HTTP {status}).")
                page_url = page.url

            # Wait for the structured data, including scripts inserted by JS.
            try:
                page.wait_for_function(
                    """() => Array.from(
                        document.querySelectorAll('script[type="application/ld+json"]')
                    ).some(script => script.textContent.includes('JobPosting'))""",
                    timeout=timeout_ms,
                )
            except TimeoutError:
                return []
            scripts = page.locator('script[type="application/ld+json"]').all_text_contents()
            return extract_jobs(scripts, page_url)
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Render a synthetic local job page.")
    mode.add_argument("--url", help="Inspect one job-detail page you are authorized to access.")
    parser.add_argument("--headed", action="store_true", help="Show the browser window.")
    args = parser.parse_args()
    try:
        if args.url:
            validate_page_url(args.url)
        jobs = inspect_page(args.url, args.headed)
    except ImportError:
        parser.exit(1, "Install the optional browser requirements first.\n")
    except (ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")
    except Exception as error:
        # Avoid dumping browser internals or potentially sensitive URLs.
        parser.exit(1, f"Browser inspection failed ({type(error).__name__}). Check Chromium installation and connectivity.\n")
    print(json.dumps(jobs, ensure_ascii=False, indent=2))
    if not jobs:
        print("No structured JobPosting metadata found. A source-specific parser may be needed.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

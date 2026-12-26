"""Discover authorized listings on a public, server-rendered careers page."""

import json
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests

from collectors.web_jobs import canonical_listing_url, normalize_job
from collectors.web_page import extract_jobs


USER_AGENT = "IranJobAggregator/0.1"
MAX_BYTES = 2_000_000


@dataclass(frozen=True)
class DirectorySource:
    directory_url: str
    detail_path_prefix: str
    max_jobs: int
    delay_seconds: int

    @classmethod
    def from_config(cls, config):
        if not isinstance(config, dict) or config.get("authorized") is not True:
            raise ValueError("Source must be explicitly authorized.")
        permission = config.get("permission_reference")
        if not isinstance(permission, str) or not permission.strip():
            raise ValueError("A private permission reference is required.")
        url = canonical_listing_url(config.get("directory_url"))
        if urlsplit(url).scheme != "https":
            raise ValueError("Directory URL must use HTTPS.")
        prefix = config.get("detail_path_prefix")
        if (not isinstance(prefix, str) or not prefix.startswith("/")
                or not prefix.endswith("/") or prefix == "/"
                or any(c in prefix for c in ("?", "#", "\\", "%"))
                or any(part in (".", "..") for part in prefix.split("/"))):
            raise ValueError("Provide a specific detail path prefix ending in '/'.")
        limit = config.get("max_jobs", 10)
        delay = config.get("delay_seconds", 3)
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("max_jobs must be an integer from 1 to 20.")
        if type(delay) is not int or not 3 <= delay <= 300:
            raise ValueError("delay_seconds must be an integer from 3 to 300.")
        return cls(url, prefix, limit, delay)


class ListingHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.scripts = []
        self._script = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        if tag == "script" and (attrs.get("type") or "").lower() == "application/ld+json":
            self._script = []

    def handle_data(self, data):
        if self._script is not None:
            self._script.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._script is not None:
            self.scripts.append("".join(self._script))
            self._script = None


def parse_html(html):
    parser = ListingHTMLParser()
    parser.feed(html)
    parser.close()
    return parser


def discover_urls(html, source):
    """Select same-origin, configured detail links; never follow pagination."""
    found = {}
    base = urlsplit(source.directory_url)
    for link in parse_html(html).links:
        try:
            url = canonical_listing_url(urljoin(source.directory_url, link))
            parsed = urlsplit(url)
            path = unquote(parsed.path)
            if (parsed.scheme != base.scheme or parsed.netloc != base.netloc
                    or not path.startswith(source.detail_path_prefix)
                    or path == source.detail_path_prefix
                    or any(part in (".", "..") for part in path.split("/"))
                    or "\\" in path or url == source.directory_url):
                continue
        except ValueError:
            continue
        found[url] = None
    return list(found)[:source.max_jobs]


class PublicFetcher:
    """Bounded HTTP reader; no login, redirects, proxy rotation or retries."""

    def __init__(self, session):
        self.session = session

    def get(self, url, *, robots=False):
        with self.session.get(
            url, headers={"User-Agent": USER_AGENT}, timeout=(5, 15),
            allow_redirects=False, stream=True,
        ) as response:
            if robots and response.status_code == 404:
                return None
            if response.status_code != 200:
                raise RuntimeError(f"Source returned HTTP {response.status_code}.")
            data = bytearray()
            for chunk in response.iter_content(chunk_size=16384):
                data.extend(chunk)
                if len(data) > MAX_BYTES:
                    raise RuntimeError("Source response exceeds the size limit.")
            # Honor declared charset; UTF-8 is common for Iranian career pages.
            content_type = response.headers.get("Content-Type", "")
            encoding = response.encoding if "charset=" in content_type.lower() else "utf-8"
            return data.decode(encoding or "utf-8", errors="replace")


def collect_directory(source, fetcher, *, sleep=time.sleep):
    """Return one bounded batch; a denied or failed fetch aborts the batch."""
    base = urlsplit(source.directory_url)
    robots_url = urlunsplit((base.scheme, base.netloc, "/robots.txt", "", ""))
    policy = RobotFileParser(robots_url)
    robots = fetcher.get(robots_url, robots=True)
    policy.parse((robots or "").splitlines())
    interval = max(source.delay_seconds, policy.crawl_delay(USER_AGENT) or 0)
    # A configured request rate may be slower than crawl-delay.
    rate = policy.request_rate(USER_AGENT)
    if rate:
        if rate.requests <= 0 or rate.seconds <= 0:
            raise RuntimeError("Invalid robots request rate; review source.")
        interval = max(interval, rate.seconds / rate.requests)
    if interval > 300:
        raise RuntimeError("Source requests a delay above the supported limit.")

    def fetch_allowed(url):
        if not policy.can_fetch(USER_AGENT, url):
            raise RuntimeError("Source robots.txt prohibits this request.")
        sleep(interval)
        return fetcher.get(url)

    links = discover_urls(fetch_allowed(source.directory_url), source)
    jobs = []
    skipped = 0
    for url in links:
        records = extract_jobs(parse_html(fetch_allowed(url)).scripts, url)
        if len(records) != 1:
            skipped += 1
            continue
        try:
            jobs.append(normalize_job(records[0]))
        except ValueError:
            skipped += 1
    return jobs, skipped, len(links)


def collect_web_directory(config_path):
    config = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
    source = DirectorySource.from_config(config)
    with requests.Session() as session:
        # Never automatically send credentials from local netrc.
        session.trust_env = False
        return collect_directory(source, PublicFetcher(session))

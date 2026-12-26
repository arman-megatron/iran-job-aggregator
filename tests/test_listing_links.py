import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from collectors.listing_links import listing_link, parse_curated_links
from collectors.telegram_channel import TelegramCollector
from publishers.production import eligible_for_publication
from publishers.telegram import format_job
from storage.database import initialize_database, ingest_jobs, get_pending_jobs


URL = "https://jobinja.ir/companies/test/jobs/AbCd/analyst"
POST = {"chat": {"id": -1001}, "message_id": 1, "text": f"Publish: yes\nLink: {URL}"}


class TestListingLinks(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(listing_link(URL + "?_ref=16")[1], URL)
        self.assertEqual(listing_link("https://t.me/s/CE_Job/123?single")[1], "https://t.me/ce_job/123")
        self.assertEqual(listing_link("https://www.linkedin.com/jobs/view/analyst-123?trk=x")[1],
                         "https://www.linkedin.com/jobs/view/123")
        self.assertEqual(listing_link("https://www.linkedin.com/feed/update/urn:li:activity:123/?trk=x")[0],
                         "linkedin:post:123")
        self.assertEqual(listing_link("https://www.linkedin.com/posts/employer_hiring-activity-123-xyz")[0],
                         "linkedin:post:123")

    def test_reject_other_and_malformed_links(self):
        for url in ("https://jobvision.ir/jobs/123", "https://jobinja.ir/jobs",
                    "https://jobinja.ir.evil.com/companies/test/jobs/AbCd",
                    "https://jobinja.ir@evil.com/companies/test/jobs/AbCd",
                    "https://t.me/unknown/1", "https://t.me/ce_job",
                    "https://t.me/c/1001/2", "https://t.me/ce_job/1#x",
                    URL + "%2fextra", "https://linkedin.com/in/person", URL.replace("https:", "http:")):
            with self.subTest(url=url), self.assertRaises(ValueError):
                listing_link(url)

    def test_approval_and_shape(self):
        for post in ({**POST, "forward_origin": {"type": "channel"}},
                     {**POST, "has_protected_content": True},
                     {**POST, "text": f"Link: {URL}"},
                     {**POST, "text": POST["text"] + "\nExtra text"}):
            with self.assertRaises(ValueError):
                parse_curated_links(post)

    def test_dedup_format_and_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "test.db")
            initialize_database(db)
            jobs = parse_curated_links(POST)
            self.assertEqual(ingest_jobs(jobs, db)["inserted"], 1)
            repost = {**POST, "message_id": 2, "text": POST["text"] + "?_ref=3"}
            self.assertEqual(ingest_jobs(parse_curated_links(repost), db)["duplicate"], 1)
            self.assertEqual(get_pending_jobs(db, "curated-link", {-1002}), [])
            row, = get_pending_jobs(db, "curated-link", {-1001})
            self.assertTrue(eligible_for_publication(row))
            self.assertIn(URL, format_job(row, True))
            self.assertNotIn(row[4], format_job(row, True))
            self.assertFalse(eligible_for_publication((*row[:-1], "https://evil.com/x")))

    @patch("collectors.telegram_channel.telegram_request")
    def test_only_own_production_intake(self, api):
        api.return_value = [
            {"update_id": 1, "channel_post": POST},
            {"update_id": 2, "channel_post": {**POST, "chat": {"id": -1002}}},
        ]
        self.assertEqual(len(TelegramCollector("token", -1001, [-1002], production=True).collect().jobs), 1)
        self.assertEqual(TelegramCollector("token", -1001).collect().jobs, [])

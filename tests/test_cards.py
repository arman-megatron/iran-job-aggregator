import tempfile
import unittest
from unittest.mock import patch
from publishers.cards import public_message, render
from publishers.revisions import refresh_cards
from collectors.listing_links import parse_curated_links
from storage.database import initialize_database, ingest_jobs
from storage.publication import claim_publication, complete_publication


class TestCards(unittest.TestCase):
    def test_real_card_layout(self):
        for url, fact in [("https://jobinja.ir/companies/behtarino/jobs/tn0k", "۳۵ میلیون"),
                          ("https://t.me/ce_job/1417", "AI engineer position"),
                          ("https://www.linkedin.com/feed/update/urn:li:activity:7540405911765315584/", "حضوری")]:
            text = public_message((1, "", "", None, "2099-12-31", "curated-link", None, url))
            self.assertIn(fact, text)
            self.assertIn('href="' + url + '"', text)
            self.assertNotIn("منبع", text)
            self.assertNotIn("2099", text)
            self.assertNotIn("بررسی کنید", text)

    def test_structured_card_shows_transparency_not_employer_quality(self):
        card = dict(title="تحلیلگر", company="شرکت الف", location="تهران", duties=["تحلیل"], work="تمام وقت")
        job = (1, card["title"], card["company"], "تهران", "2099-12-31", "curated-link", None, "https://t.me/ce_job/999", card)
        text = public_message(job)
        self.assertIn("شفافیت اطلاعات آگهی", text)
        self.assertIn("نه کیفیت کارفرما", text)
        self.assertIn("از ۱۰۰", text)
        self.assertLess(text.index("ارسال رزومه"), text.index("مسئولیت‌ها"))
        self.assertNotIn("شفافیت اطلاعات", render(card, job[7], ""))

    def test_escape(self):
        text = render(dict(title="<IT>", company="A&B"), "https://company.ir/?a=1&b=2", "")
        self.assertIn("&lt;IT&gt;", text)
        self.assertIn("A&amp;B", text)
        self.assertIn("&amp;b=2", text)

    @patch("publishers.revisions.verify_public_destination", return_value=-2)
    @patch("publishers.revisions.telegram_request", return_value={"message_id": 7})
    def test_edit_once_only_in_matching_channel(self, api, verify):
        with tempfile.TemporaryDirectory() as folder:
            path = folder + "/jobs.db"
            initialize_database(path)
            jobs = parse_curated_links({"chat": {"id": -1}, "text": "Publish: yes\nLink: https://t.me/ce_job/1417"})
            ingest_jobs(jobs, path)
            claim_publication(1, -2, path)
            complete_publication(1, 7, path)
            refresh_cards("token", -3, path)
            api.assert_not_called()
            refresh_cards("token", -1, path)
            refresh_cards("token", -1, path)
            api.assert_called_once()
            self.assertEqual(api.call_args.args[1], "editMessageText")
            self.assertEqual(api.call_args.args[2]["message_id"], 7)

    def test_intake_roundtrip_and_replay(self):
        from storage.database import get_pending_jobs
        from publishers.production import eligible_for_publication
        with tempfile.TemporaryDirectory() as folder:
            path = folder + "/jobs.db"
            initialize_database(path)
            post = {"chat": {"id": -1}, "text": "Publish: yes\nLink: https://t.me/ce_job/888"}
            ingest_jobs(parse_curated_links(post), path)
            post["text"] += "\nTitle: تحلیلگر\nCompany: شرکت الف\nWork: دورکاری\nSkills: SQL | Python\nDuties: گزارش‌گیری\nTags: داده | تحلیل"
            jobs = parse_curated_links(post)
            ingest_jobs(jobs, path)
            initialize_database(path)
            job, = get_pending_jobs(path, "curated-link", {-1})
            self.assertTrue(eligible_for_publication(job))
            self.assertIn("• SQL\n• Python", public_message(job))
            self.assertIn("#داده", public_message(job))
            self.assertEqual(ingest_jobs(jobs, path)["duplicate"], 1)
            self.assertEqual(get_pending_jobs(path, "curated-link", {-2}), [])

    def test_incomplete_intake_rejected(self):
        with self.assertRaises(ValueError):
            parse_curated_links({"chat": {"id": -1}, "text": "Publish: yes\nLink: https://t.me/ce_job/888\nTitle: عنوان"})

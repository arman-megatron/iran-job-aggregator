import os
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from publishers.telegram import publish_jobs
from storage.database import initialize_database, ingest_jobs, get_pending_jobs, mark_published
from storage.dedup import matching_url


DEADLINE = (date.today() + timedelta(days=30)).isoformat()
URL = "https://example.com/jobs/123?job=42"


def job(source="direct", source_id="1", title="Data Analyst", company="Example",
        city="Tehran", deadline=DEADLINE, application_url=URL, origin_url=None):
    return (source, source_id, title, company, city, deadline, application_url, origin_url)


class TestCrossSourceDedup(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "jobs.db"
        initialize_database(self.db)

    def test_application_matches_web_origin_and_preserves_original(self):
        direct = job(title="Data  Analyst", application_url=URL + "&utm_source=telegram")
        web = job("web:example.com", URL, title="data analyst", company="EXAMPLE",
                  application_url=None, origin_url=URL)
        self.assertEqual(ingest_jobs([direct, web], self.db),
                         {"inserted": 1, "duplicate": 1, "expired": 0})
        stored = get_pending_jobs(self.db, "direct")[0]
        self.assertEqual(stored[1], direct[2])
        self.assertEqual(stored[6], direct[6])
        self.assertEqual(get_pending_jobs(self.db, "web:example.com"), [])

    def test_persian_forms_and_published_record(self):
        first = job("telegram", "-1001:1", title="تحليلگر داده", company="شركت ۱۲")
        second = job(title="تحلیلگر داده", company="شرکت 12")
        ingest_jobs([first], self.db)
        mark_published(get_pending_jobs(self.db, "telegram")[0][0], self.db)
        self.assertEqual(ingest_jobs([second], self.db)["duplicate"], 1)

    def test_distinct_details_never_merged(self):
        ingest_jobs([job()], self.db)
        distinct = [
            job("telegram", "2", title="Senior Data Analyst"),
            job("telegram", "3", company="Other"),
            job("telegram", "4", city="Shiraz"),
            job("telegram", "5", deadline=(date.today() + timedelta(days=31)).isoformat()),
            job("telegram", "6", application_url="https://example.com/jobs/123?job=43"),
        ]
        self.assertEqual(ingest_jobs(distinct, self.db)["inserted"], 5)

    def test_no_shared_specific_url_or_missing_city(self):
        for i, url in enumerate((None, "https://example.com/", "https://example.com/careers")):
            self.assertEqual(ingest_jobs([
                job("direct", f"direct-{i}", application_url=url),
                job("web:example.com", f"web-{i}", application_url=None, origin_url=url),
            ], self.db)["inserted"], 2)
        self.assertEqual(ingest_jobs([
            job("direct", "missing-city", city=None),
            job("web:example.com", "missing-city", city=None, application_url=None, origin_url=URL),
        ], self.db)["inserted"], 2)

    def test_same_source_distinct_ids_not_conflated(self):
        self.assertEqual(ingest_jobs([job(source_id="1"), job(source_id="2")], self.db)["inserted"], 2)

    def test_curated_identity_survives_chat_change_and_metadata_differences(self):
        url = "https://jobinja.ir/companies/acme/jobs/abc"
        first = job("curated-link", "-1001:jobinja:abc", origin_url=url, application_url=None)
        second = job("curated-link", "-1002:jobinja:abc", title="Translated role",
                     origin_url=url + "/role", application_url=None)
        third = job("telegram", "-1001:7", title="Different wording", application_url=url)
        self.assertEqual(ingest_jobs([first, second, third], self.db)["duplicate"], 2)
        self.assertEqual(ingest_jobs([job("curated-link", "-1002:jobinja:def", origin_url=url.replace("abc", "def"), application_url=None)], self.db)["inserted"], 1)

    def test_curated_url_dedup_matches_existing_noncurated_post(self):
        url = "https://t.me/ce_job/123"
        first = job("telegram", "-1001:1", application_url=url)
        second = job("curated-link", "-1002:telegram:ce_job:123", title="Another language", origin_url=url, application_url=None)
        self.assertEqual(ingest_jobs([first, second], self.db)["duplicate"], 1)

    def test_matching_helper_keeps_meaningful_query_and_fragment(self):
        self.assertEqual(matching_url("https://EXAMPLE.com:443/jobs/1?id=2&utm_source=x#role"),
                         "https://example.com/jobs/1?id=2#role")
        self.assertNotEqual(matching_url(URL+"#a"), matching_url(URL+"#b"))
        self.assertIsNone(matching_url("https://user:pass@example.com/jobs/1"))

    def legacy_database(self, first_published=False):
        db_path = self.db.with_name("legacy.db")
        with closing(sqlite3.connect(db_path)) as db:
            db.execute("""
                CREATE TABLE jobs (
                    id INTEGER PRIMARY KEY, source TEXT NOT NULL, source_id TEXT NOT NULL,
                    title TEXT NOT NULL, company TEXT NOT NULL, city TEXT, expires_at TEXT NOT NULL,
                    application_url TEXT, origin_url TEXT, is_published INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(source, source_id)
                )
            """)
            db.executemany("""
                INSERT INTO jobs (source, source_id, title, company, city, expires_at,
                                 application_url, origin_url, is_published)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, [
                (*job(), int(first_published)),
                (*job("web:example.com", URL, application_url=None, origin_url=URL), 0),
            ])
            db.commit()
        initialize_database(db_path)
        initialize_database(db_path)
        return db_path

    def test_migration_preserves_rows_and_backfills_published_fingerprint(self):
        db = self.legacy_database(first_published=True)
        self.assertEqual(get_pending_jobs(db, "web:example.com"), [])
        self.assertEqual(ingest_jobs([job("telegram", "-1001:1")], db)["duplicate"], 1)
        with closing(sqlite3.connect(db)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 2)
            self.assertEqual(conn.execute("SELECT SUM(is_published) FROM jobs").fetchone()[0], 1)

    @patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "fake", "TELEGRAM_CHAT_ID": "-1001"})
    @patch("publishers.telegram.telegram_request")
    def test_legacy_mixed_batch_publishes_once(self, api):
        db = self.legacy_database()
        mixed = get_pending_jobs(db, "direct") + get_pending_jobs(db, "web:example.com")
        self.assertEqual(len(mixed), 2)
        api.side_effect = [
            {"type": "channel", "title": "Iran Job Aggregator - Test"},
            {"message_id": 42},
        ]
        self.assertEqual(publish_jobs(mixed, db), 1)
        self.assertEqual([x.args[1] for x in api.call_args_list], ["getChat", "sendMessage"])
        self.assertEqual(get_pending_jobs(db, "web:example.com"), [])


if __name__ == "__main__":
    unittest.main()

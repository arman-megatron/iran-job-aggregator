import json
import unittest

from collectors.web_page import extract_jobs, validate_page_url


class TestWebPage(unittest.TestCase):
    def test_extract_from_graph(self):
        data = {"@graph": [
            {"@type": "Organization", "name": "Ignore"},
            {"@type": ["Thing", "JobPosting"], "title": "Analyst",
             "hiringOrganization": {"name": "Example"},
             "jobLocation": [
                 {"address": {"addressLocality": "Tehran"}},
                 {"address": {"addressLocality": "Shiraz"}}
             ], "validThrough": "2027-12-31"}
        ]}
        jobs = extract_jobs([json.dumps(data)], "https://example.com/job")
        self.assertEqual(jobs, [{
            "title": "Analyst", "company": "Example", "city": "Tehran, Shiraz",
            "deadline": "2027-12-31", "source_url": "https://example.com/job"
        }])

    def test_missing_fields_never_invented(self):
        jobs = extract_jobs(['{"@type": "JobPosting", "title": "Analyst"}'], None)
        self.assertIsNone(jobs[0]["deadline"])
        self.assertIsNone(jobs[0]["company"])
        self.assertIsNone(jobs[0]["city"])

    def test_ignore_invalid_and_unrelated_metadata(self):
        self.assertEqual(extract_jobs(["broken", '{"@type": "WebPage"}'], None), [])

    def test_deduplicate_repeated_structured_data(self):
        data = '{"@type": "https://schema.org/JobPosting", "title": "Analyst"}'
        self.assertEqual(len(extract_jobs([data, data], None)), 1)

    def test_validate_url(self):
        self.assertEqual(validate_page_url("https://example.com/jobs/1"),
                         "https://example.com/jobs/1")
        for url in ("file:///tmp/test", "ftp://example.com", "https://user:pass@example.com"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_page_url(url)


if __name__ == "__main__":
    unittest.main()

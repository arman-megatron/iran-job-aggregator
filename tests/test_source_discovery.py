import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.source_coverage import SOURCES, MAX_PER_REVIEW, MAX_PER_SOURCE
from tools.source_discovery import main, plan_review, template


def link(source, n):
    if source == "jobinja":
        return f"https://jobinja.ir/companies/example/jobs/{n}"
    if source == "linkedin:post":
        return f"https://www.linkedin.com/feed/update/urn:li:activity:{n}/"
    channel = source.split(":")[1]
    return f"https://t.me/{channel}/{n}"


class SourceDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.record = template()
        self.rows = self.record["sources"]

    def test_round_robin_and_limits(self):
        for source in SOURCES:
            self.rows[source]["leads"] = [link(source, i) for i in range(1, 5)]
        result = plan_review(self.record)
        self.assertEqual(len(result["planned"]), MAX_PER_REVIEW)
        self.assertEqual([row["source"] for row in result["planned"][:11]], list(SOURCES))
        self.assertEqual(result["planned"][11]["source"], SOURCES[0])
        self.assertTrue(all(row["proposed_direct_attempts"] <= MAX_PER_SOURCE
                            for row in result["sources"].values()))
        self.assertEqual(result["direct_attempts_reported_before_plan"], 0)
        self.assertEqual(result["not_planned"]["deferred"], 32)
        for flag in ("source_access_verified", "eligibility_verified",
                     "complete_history_proven", "publication_approved"):
            self.assertFalse(result[flag])

    def test_prior_attempts_and_blocked_sources(self):
        self.rows["jobinja"].update(status="no_verified",
                                    attempted=[link("jobinja", i) for i in range(10, 13)],
                                    leads=[link("jobinja", i) for i in range(1, 5)])
        self.rows["telegram:ce_job"].update(status="blocked",
                                           attempted=[link("telegram:ce_job", 10)],
                                           leads=[link("telegram:ce_job", 1)])
        self.rows["linkedin:post"]["leads"] = [link("linkedin:post", 1)]
        plan = plan_review(self.record)
        self.assertEqual([row["source"] for row in plan["planned"]], ["linkedin:post", "jobinja"])
        self.assertEqual(plan["not_planned"]["blocked"], 1)
        self.assertEqual(plan["not_planned"]["deferred"], 3)
        self.assertEqual(plan["direct_attempts_remaining_before_plan"], 8)
        self.assertEqual(plan["sources"]["telegram:ce_job"]["status_reported"], "blocked")

    def test_identity_filters_and_tracking_removal(self):
        self.rows["telegram:ce_job"].update(
            status="no_verified", attempted=["https://t.me/s/CE_Job/42"],
            leads=["https://t.me/ce_job/42", "https://t.me/CE_Job/43?utm_content=private",
                   "https://t.me/s/ce_job/43", "https://t.me/s/ce_job/44"])
        result = plan_review(self.record, ["telegram:ce_job:44"])
        self.assertEqual(result["planned"], [{"source": "telegram:ce_job",
                                              "source_key": "telegram:ce_job:43",
                                              "url": "https://t.me/ce_job/43"}])
        self.assertEqual(result["not_planned"]["already_attempted"], 1)
        self.assertEqual(result["not_planned"]["duplicate_input"], 1)
        self.assertEqual(result["not_planned"]["in_prior_history"], 1)
        self.assertNotIn("private", json.dumps(result))

    def test_canonical_direct_identity_roundtrip(self):
        from collectors.listing_links import listing_link

        self.rows["jobinja"]["leads"] = [
            "https://www.jobinja.ir/companies/example/jobs/a12/description?ref=private",
            "https://jobinja.ir/companies/example/jobs/a12/alternate-title",
        ]
        self.rows["linkedin:post"]["leads"] = [
            "https://ir.linkedin.com/posts/employer-activity-123-abc?trk=private",
            "https://www.linkedin.com/feed/update/urn:li:activity:123/",
        ]
        result = plan_review(self.record)
        self.assertEqual(len(result["planned"]), 2)
        self.assertEqual(result["not_planned"]["duplicate_input"], 2)
        self.assertEqual(result["planned"][0]["url"],
                         "https://jobinja.ir/companies/example/jobs/a12/description")
        self.assertEqual(result["planned"][1]["url"],
                         "https://www.linkedin.com/posts/employer-activity-123-abc")
        for lead in result["planned"]:
            self.assertEqual(listing_link(lead["url"])[0], lead["source_key"])
        self.assertNotIn("private", json.dumps(result))

    def test_wrong_source_and_non_public_post_routes(self):
        self.rows["jobinja"]["leads"] = [
            link("telegram:ce_job", 1), "https://t.me/unlisted/1",
            "https://www.linkedin.com/jobs/view/123", "https://example.com/secret",
        ]
        plan = plan_review(self.record)
        self.assertEqual(plan["planned"], [])
        self.assertEqual(plan["not_planned"]["source_mismatch"], 1)
        self.assertEqual(plan["not_planned"]["out_of_scope"], 1)
        self.assertEqual(plan["not_planned"]["unsupported"], 2)
        self.assertNotIn("secret", json.dumps(plan))

    def test_remaining_zero_and_stop_at_three_selected(self):
        for source in SOURCES[:3]:
            self.rows[source].update(status="no_verified",
                                     attempted=[link(source, i) for i in range(1, 5)])
        self.rows[SOURCES[3]]["leads"] = [link(SOURCES[3], 9)]
        self.assertEqual(plan_review(self.record)["planned"], [])
        self.record["selected"] = 3
        self.rows[SOURCES[2]]["attempted"] = []
        self.rows[SOURCES[0]]["status"] = "verified"
        result = plan_review(self.record)
        self.assertEqual(result["planned"], [])
        self.assertEqual(result["direct_attempts_remaining_before_plan"], 4)
        self.assertEqual(result["not_planned"]["deferred"], 1)

    def test_failed_attempt_still_counts(self):
        self.rows["jobinja"].update(status="blocked",
                                    attempted=["https://jobinja.ir/invalid"],
                                    leads=[link("jobinja", i) for i in range(1, 5)])
        for source in SOURCES[1:4]:
            self.rows[source]["leads"] = [link(source, i) for i in range(1, 5)]
        result = plan_review(self.record)
        self.assertEqual(result["direct_attempts_reported_before_plan"], 1)
        self.assertEqual(len(result["planned"]), 11)
        self.assertEqual(result["not_planned"]["blocked"], 4)
        self.assertTrue(all(row["source"] != "jobinja" for row in result["planned"]))

    def test_invalid_budget_rows_and_excess_input(self):
        with self.assertRaises(ValueError):
            plan_review({"sources": {}})
        for key in ("selected", "sources"):
            with self.subTest(key=key):
                record = template()
                record.pop(key)
                with self.assertRaises(ValueError):
                    plan_review(record)
        for changes in ({"leads": [link("jobinja", i) for i in range(1, 6)]},
                        {"status": "blocked", "attempted": [link("linkedin:post", 1)]},
                        {"status": "unchecked", "attempted": [link("jobinja", 1)]},
                        {"status": "search_only", "attempted": [link("jobinja", 1)]},
                        {"status": "verified"}, {"status": "invalid"}, {"leads": [1]}):
            with self.subTest(changes=changes):
                record = template()
                record["sources"]["jobinja"].update(changes)
                with self.assertRaises(ValueError):
                    plan_review(record)
        for source in SOURCES[:4]:
            self.rows[source].update(status="no_verified",
                                     attempted=[link(source, i) for i in range(1, 5)])
        with self.assertRaises(ValueError):
            plan_review(self.record)
        with self.assertRaises(ValueError):
            plan_review(dict(template(), selected=True))

    def test_cli_blank_template_and_redaction(self):
        with redirect_stdout(io.StringIO()) as output:
            main(["--template"])
        self.assertEqual(json.loads(output.getvalue()), template())
        with TemporaryDirectory() as directory:
            inputs = Path(directory) / "private-plan.json"
            history = Path(directory) / "base.json"
            history.write_text("[]", encoding="utf-8")
            self.rows["jobinja"]["leads"] = [link("jobinja", 1)]
            inputs.write_text(json.dumps(self.record), encoding="utf-8-sig")
            with patch("tools.source_discovery.legacy_history", return_value=[]):
                with redirect_stdout(io.StringIO()) as output:
                    main(["--input", str(inputs), "--history", str(history)])
                self.assertEqual(len(json.loads(output.getvalue())["planned"]), 1)
                inputs.write_text('{"selected":0,"selected":3,"private":"secret"}',
                                  encoding="utf-8")
                with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                    main(["--input", str(inputs), "--history", str(history)])
                self.assertNotIn("secret", err.getvalue())


if __name__ == "__main__":
    unittest.main()

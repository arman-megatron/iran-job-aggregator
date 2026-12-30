import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.linkedin_discovery import load_links, plan_review


def post(n):
    return f"https://www.linkedin.com/feed/update/urn:li:activity:{n}/"


class TestLinkedInDiscovery(unittest.TestCase):
    def test_limit_no_approval(self):
        plan = plan_review([post(n) for n in range(1, 8)], [],
                           linkedin_attempted=0, total_attempted=9)
        self.assertEqual(len(plan["planned"]), 3)
        self.assertEqual(plan["not_planned"]["deferred"], 4)
        self.assertEqual(plan["planned"][0]["url"], post(1))
        for flag in ("source_access_verified", "eligibility_verified",
                     "complete_history_proven", "publication_approved"):
            self.assertFalse(plan[flag])

    def test_exact_identity_across_paths(self):
        links = [post(1), "https://ir.linkedin.com/posts/example-activity-1-a?trk=private",
                 "https://www.linkedin.com/posts/example-activity-2-a?trk=secret",
                 post(3), post(4), post(5)]
        plan = plan_review(links, ["linkedin:post:3"], linkedin_attempted=1,
                           total_attempted=10, attempted_links=[post(4)])
        self.assertEqual([x["source_key"] for x in plan["planned"]],
                         ["linkedin:post:1", "linkedin:post:2"])
        self.assertEqual(plan["planned"][1]["url"],
                         "https://www.linkedin.com/posts/example-activity-2-a")
        self.assertEqual(plan["not_planned"]["duplicate_input"], 1)
        self.assertEqual(plan["not_planned"]["in_prior_history"], 1)
        self.assertEqual(plan["not_planned"]["already_attempted"], 1)
        self.assertEqual(plan["not_planned"]["deferred"], 1)
        self.assertNotIn("secret", json.dumps(plan))

    def test_no_scope_expansion_and_invalid_links(self):
        plan = plan_review(["https://www.linkedin.com/jobs/view/123",
                            "https://jobinja.ir/companies/company/jobs/aa",
                            "https://linkedin.com/in/person",
                            "https://linkedin.com.evil.example/feed/update/urn:li:activity:1/",
                            "https://user@example.com/secret", "https://linkedin.com:invalid/feed/update/urn:li:activity:1/"], [],
                           linkedin_attempted=0, total_attempted=0)
        self.assertEqual(plan["planned"], [])
        self.assertEqual(plan["not_planned"]["out_of_scope"], 2)
        self.assertEqual(plan["not_planned"]["unsupported"], 4)
        self.assertNotIn("secret", json.dumps(plan))

    def test_blocked_and_same_run_alias(self):
        plan = plan_review(["https://www.linkedin.com/posts/example-activity-7-a", post(8)], [],
                           linkedin_attempted=1, total_attempted=3,
                           attempted_links=[post(7)], source_blocked=True)
        self.assertEqual(plan["planned"], [])
        self.assertEqual(plan["not_planned"]["already_attempted"], 1)
        self.assertEqual(plan["not_planned"]["deferred"], 1)

    def test_attempt_budget_validation(self):
        for linkedin, total, attempted in ((1, 0, [post(1)]), (5, 5, []),
                                           (0, 13, []), (1, 3, []), (False, 0, [])):
            with self.subTest(linkedin=linkedin, total=total), self.assertRaises(ValueError):
                plan_review([post(9)], [], linkedin_attempted=linkedin,
                            total_attempted=total, attempted_links=attempted)
        with self.assertRaises(ValueError):
            plan_review([post(n) for n in range(13)], [], linkedin_attempted=0,
                        total_attempted=0)

    def test_private_input_bounds_and_bom(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "links.json"
            path.write_text(json.dumps([post(1)]), encoding="utf-8-sig")
            self.assertEqual(load_links(path), [post(1)])
            path.write_text('[1]', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_links(path)
            path.write_bytes(b' ' * 17000)
            with self.assertRaises(ValueError):
                load_links(path)


if __name__ == "__main__":
    unittest.main()

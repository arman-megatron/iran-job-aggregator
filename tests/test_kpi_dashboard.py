"""Integration check of the actual offline dashboard and Python report contract."""
from datetime import date
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from tools.product_kpis import build_report
from tools.source_coverage import SOURCES

PAGE = Path(__file__).resolve().parents[1] / "examples" / "product-kpi-dashboard.html"


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.remote = []
        self.policies = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        for attr in ("src", "href", "action", "srcset"):
            if attr in attrs and attrs[attr] and not attrs[attr].startswith("#"):
                self.remote.append((tag, attr))
        if attrs.get("http-equiv", "").lower() == "content-security-policy":
            self.policies.append(attrs.get("content"))


class DashboardContractTest(unittest.TestCase):
    def test_local_page_has_no_external_resources_and_unique_ids(self):
        text = PAGE.read_text(encoding="utf-8")
        page = PageParser()
        page.feed(text)
        self.assertEqual(len(page.ids), len(set(page.ids)))
        self.assertEqual(page.remote, [])
        self.assertIn("connect-src 'none'", page.policies[0])
        self.assertIn('dir="rtl"', text)
        self.assertNotIn("innerHTML", text)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable; browser contract check requires JS runtime")
    def test_actual_javascript_accepts_python_output_and_rejects_bad_rows(self):
        row = {"run_id": "synthetic", "review": {
            "utc_date": "2026-01-01",
            "sources": {name: {"status": "unchecked", "reviewed": 0, "verified": 0,
                               "rejected": {}} for name in SOURCES},
        }}
        row["review"]["sources"]["jobinja"] = {
            "status": "verified", "reviewed": 2, "verified": 1, "rejected": {"duplicate": 1}}
        start = date(2026, 1, 1)
        publication = dict(report_day="2026-01-02", timezone="Asia/Tehran",
                           journal_scope="all_recorded_destinations",
                           confirmed_sent_on_day=1, confirmed_sent_snapshot=1,
                           confirmed_sent_unknown_day=0, unresolved_started_on_day=0,
                           unresolved_snapshot=1, unresolved_unknown_day=0,
                           global_unresolved_snapshot=1, global_legacy_published_without_journal=0,
                           global_unpublished_without_journal_snapshot=2, global_jobs_snapshot=4)
        reports = [build_report([], start), build_report([row], start, publication)]
        script = PAGE.read_text(encoding="utf-8").split("<script>", 1)[1].split("</script>", 1)[0]
        # Compile all JS, invoke pure validator prior to DOM initialization.
        harness = """
const fs=require('fs'),vm=require('vm');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
new vm.Script(input.script);
const ctx=vm.createContext({});vm.runInContext(input.script.split('const INITIAL=')[0],ctx);
for (const report of input.reports) {
  ctx.report=report;vm.runInContext('validateReport(report)',ctx);
  const duplicate=structuredClone(report);duplicate.rows[0]=duplicate.rows[1];
  ctx.report=duplicate;
  let rejected=false;try{vm.runInContext('validateReport(report)',ctx);}catch(e){rejected=true;}
  if(!rejected)throw new Error('duplicate row accepted');
  const extra=structuredClone(report);extra.rows[0].private='synthetic';
  ctx.report=extra;rejected=false;
  try{vm.runInContext('validateReport(report)',ctx);}catch(e){rejected=true;}
  if(!rejected)throw new Error('unknown field accepted');
}
"""
        result = subprocess.run(["node", "-e", harness], input=json.dumps({
            "script": script, "reports": reports}), text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()

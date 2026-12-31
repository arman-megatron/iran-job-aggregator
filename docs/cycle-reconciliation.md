# Offline cycle reconciliation (E02 / E14)

A regular scheduler trigger is an opportunity to attempt publication, not
a guarantee of a post. The read-only report separates scheduler observations
from completed-cycle intake and publication outcomes. It complements
[cycle inventory diagnostics](cycle-inventory-diagnostics.md) and the
production watchdog; it does not replace the publication journal.

## Input and command

From the repository root, run:

```powershell
python -m tools.cycle_reconciliation C:\path\to\local-run-observations.json
```

Manually review the **main** branch Cloud job aggregator workflow history
and its actual production-cycle logs. Record only the normalized fields
below in a local JSON file (not committed). The following two observations
are illustrative, not production evidence:

```json
{
  "observed_utc": "2026-12-30T10:15:00Z",
  "runs": [
    {
      "run_id": "1",
      "event": "schedule",
      "created_utc": "2026-12-30T09:07:00Z",
      "status": "failed",
      "summary": null
    },
    {
      "run_id": "2",
      "event": "push",
      "created_utc": "2026-12-30T10:09:22Z",
      "status": "success",
      "summary": {
        "event": "production_cycle_summary",
        "telegram_pending": 0,
        "editorial_current": 3,
        "editorial_batch_total": 3,
        "editorial_stale_review": 0,
        "editorial_deadline_expired": 0,
        "editorial_inserted": 3,
        "editorial_duplicate": 0,
        "editorial_expired": 0,
        "curated_pending": 3,
        "web_sources_configured": 0,
        "web_sources_failed": 0,
        "candidates_before_public_checks": 3,
        "public_policy_excluded": 0,
        "message_length_excluded": 0,
        "eligibility_excluded": 0,
        "candidate_limit_excluded": 0,
        "eligible": 3,
        "sent": 1,
        "eligible_without_confirmed_send": 2,
        "outcome": "sent"
      }
    }
  ]
}
```

Use a unique decimal-string workflow run ID, the trigger creation timestamp
(NOT necessarily runner start or completion), and the actual event
(`schedule`, `push`, or `workflow_dispatch`). Normalize workflow status to
`success`, `failed`, `cancelled`, `in_progress`, or `unknown`; queued runs may
be classified as in progress. For reruns, provide one observation per run ID
with status and summary from the same attempt, never sum multiple attempts
under one ID. Copy only the complete current-schema `production_cycle_summary`
JSON object from that attempt. If missing, inaccessible, or from the older
summary schema, use `null`; do not fill unknown counts with zeros.

Input is limited to 200 runs and 256 KiB. No job details, URLs, credentials or
destination identifiers are accepted. Duplicate IDs/JSON keys, future or
offset-free timestamps, invalid counter relationships, inconsistent outcomes,
and extra fields fail closed with exit code 2 and a fixed diagnostic.

## Reading the result

- **Schedule:** Scheduled trigger recency and successful scheduled-trigger
  recency are separate. A push or manual run does not reset those clocks.
  The watchdog thresholds (75 / 180 minutes) classify delayed / stale
  observations. The offline report cannot apply the live monitor's
  [idle warning conditions](ops-health.md). An observed trigger gap is not proof of missing scheduled
  slots: incomplete observation history can show the same gap. The absence
  of observations means unknown, not that no execution occurred. A successful
  scheduled run without a summary is still not evidence of publication.
- **Cycle outcome:** A successful sending-mode summary with zero candidates
  before checks is different from all candidates being excluded. Positive
  eligible count with zero reported sends is different again; pacing or
  resolution elsewhere may explain it. A preview is not a sending
  cycle. Non-success runs and missing summaries are counted separately.
- **Intake, exclusions and candidate cap:** The successful sending-mode
  aggregate shows batch current/stale/deadline-expired disposition,
  inserted/duplicate/expired ingestion counts, public policy and rendered
  length exclusions, candidate cap and reported sends. Validation checks
  both dispositions, total eligibility arithmetic, the current 20-candidate
  examination cap, at most one send, and outcome consistency. Aggregate
  counters are observations across runs, potentially of the same records,
  not unique vacancies. Totals are null when there are no successful
  sending-mode summaries. A stale verification is not a verified closure.
- **Publication:** The example has one reported send in a successful cycle
  and two eligible observations without a confirmed send. The latter is not
  an authoritative remaining queue. If an unsuccessful run emitted a
  summary, its reported send count is retained separately; the failure is
  not evidence that no post was sent. The report cannot reconcile the
  publication journal, establish posting cadence, or authorize a retry.

The tool neither connects to production nor reads the live queue, fetches
sources, edits workflows, writes records, sends messages, or requests a
manual run. Follow existing publication-journal procedures when a send is
uncertain; never rerun merely to replace an unknown result with a success.

## Validation

```powershell
python -m unittest discover -s tests -p test_cycle_reconciliation.py
```

The regression fixtures are synthetic and include prior scheduled-trigger
gaps, unrelated successful push publication, missing/failed summaries, preview
mode, exclusions, cap, duplicate IDs, arithmetic and timestamp failures.
The fixtures do not assert whether current live production is healthy.

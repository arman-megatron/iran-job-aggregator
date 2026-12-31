# MVP stability checkpoints — Sprints 3–5

These three development slices extend PR #40. They are offline and do not
change the approved sources, review budget, editorial batch, cloud schedule,
database schema, bot or destination. No real candidate or database evidence
belongs in Git. This scope follows the outstanding backlog dependencies;
the original sprint-by-sprint plan was unavailable.

| Sprint | Backlog | Delivered | Operational evidence still needed |
| --- | --- | --- | --- |
| 3 — Stability measurement | A01/A02/E14/E02 | Seven-day report using source coverage, cycle observations and independently reconciled daily counts | Seven completed days of real observations and delivery reconciliation |
| 4 — Recovery verification | F05/F06 | One-command sealed local export → backup → restore → exact schema and job/journal comparison | Fresh authorized production export, private storage and independent freshness/reconciliation |
| 5 — Queue rehearsal | E01/E04/E15/E07/E08/E10 | Snapshot-backed, read-only policy and queue rehearsal | Approved cap/windows, production recovery gate, durable queue/DLQ and isolated transaction/concurrency tests |

## Sprint 3 — Seven-day target check

Run from the repository root in PowerShell. Keep inputs in an access-controlled
local directory. The reviews file has the existing format in
[source-weekly-review.md](source-weekly-review.md). The optional cycle document
has the format in [cycle-reconciliation.md](cycle-reconciliation.md); it is
reported independently and is never a substitute for the delivery journal.

```powershell
python -m tools.stability_report --start 2026-12-23 --reviews data\source-review-week.json --daily-evidence data\daily-evidence.json --cycles data\cycles.json
```

The start is inclusive and the next six UTC dates must be completed. For each
day, privately reconcile actual identities across sources and prior days.
For delivery metrics use an attempt cohort (original UTC date the request
was attempted), including confirmed, failed and uncertain outcomes. A deferred
eligible observation was not necessarily attempted. An uncertain attempt stays
in the denominator and is not counted as a confirmation. Only independently
confirmed duplicate publications contribute to the duplicate count. If a
population is incomplete or its outcome cannot be established, use null for
its count. Do not infer a complete attempt history from a journal that may
have had claims released, or equate repeated sightings with newly verified
vacancies. This format **requires** a human-reconciled input, rather than
automatically computing unique counts from source review totals.

Synthetic format example (one row of seven, incomplete):

```json
[
  {
    "utc_date": "2026-12-23",
    "new_verified_vacancies": null,
    "delivery_attempts": 4,
    "confirmed_deliveries": 3,
    "duplicate_publications": null
  }
]
```

The target metrics are mean new verified vacancies ≥20 per UTC day, confirmed
deliveries / attempts ≥95%, and zero duplicate publications over seven days.
Missing days/counts propagate unknown; zero attempts yields undefined success
rate. Impossible counts, mixed cohort fields and duplicate dates are rejected.
Source outcomes remain separately reported even if reconciled counts are
missing. These are reported targets, not an authenticated production readiness
certificate. The 3-selected-per-review and 1-send-per-cycle limits remain;
20 verified observations per day is not a promise of 20 publications per day.
The recovery and independent incident-diagnosis checks remain separate.

## Sprint 4 — Isolated recovery drill

Follow [backup-recovery.md](backup-recovery.md) for private export and storage.

```powershell
python -m tools.recovery_drill --export $export --bundle $bundle --destination $restored
```

Choose existing sealed SQLite export and **new** bundle and destination paths.
The command preserves the export, refuses live WAL/journal sidecars and checks
unchanged file digests. It compares schema definitions plus every row of
`jobs` and `publication_attempts` in primary-key order, including unresolved
claims. It reports only aggregate counts, elapsed backup/restore times and
local verification flags. It cannot establish export freshness or certify
other tables' row contents, remote restore, encryption or disaster recovery.
A failure leaves new files private for investigation. Never aim a publisher
at the restored database.

## Sprint 5 — Read-only rehearsal

Use an isolated export or restored file, a private operator-reviewed list of
candidate observations and an explicit policy. Queue time and review date are
provided independently because the production schema has no durable enqueue
timestamp. The input must bind to the exact snapshot's SHA-256; supplied
candidate IDs must be current curated records in that snapshot. No automatic
inference of facts, source access or candidate freshness is performed.

```powershell
python -m tools.queue_snapshot --source $restored --evidence data\queue-evidence.json --policy data\queue-policy.json --at 2026-12-30T08:00:00Z
```

Set the already authorized numeric `TELEGRAM_PRODUCTION_CHAT_ID` and
`TELEGRAM_PRODUCTION_SOURCE_CHAT_ID` privately in the environment. The tool
restricts candidates to that production intake and never calls Telegram or outputs the IDs. Example
policy below is synthetic, not an adopted cap/window:

```json
{"enabled": true, "daily_cap": 3, "min_gap_minutes": 15, "windows": [[540, 1020]]}
```

Example private evidence shape (replace the digest and use actual verified
facts or null/false; never commit it):

```json
{
  "snapshot_sha256": "REPLACE_WITH_EXACT_PRIVATE_SHA256",
  "candidates": [
    {"job_id": 1, "queued_at": "2026-12-30T07:00:00Z",
     "reviewed_on_utc": "2026-12-30", "facts_verified": true}
  ]
}
```

The adapter applies existing public eligibility/card limits and suppresses
published or cross-source published matches. It reads all confirmed
destination-specific timestamps and global uncertain claims. Legacy published
flags without a journal cannot establish their day/destination; they block
selection conservatively in rehearsal. It holds stale or unverified evidence,
checks Tehran window/cap and at least 15 minutes between confirmations, and
proposes at most one candidate. Unreviewed snapshot rows are counted separately.
No IDs or contents appear in output. Neither a candidate proposal nor zero
unresolved claims is authorization to send. No persistent queue, retry, DLQ,
production claim, scheduler update or emergency-stop activation is performed.

## Acceptance

```powershell
python -m unittest discover -s tests -p test_stability_report.py -v
python -m unittest discover -s tests -p test_recovery_drill.py -v
python -m unittest discover -s tests -p test_queue_snapshot.py -v
python -m unittest discover -s tests -v
```

Tests exercise synthetic evidence, missing and contradictory counts, identical
row reconciliation, same-count tampering, sidecars, no overwrite, uncertain
claims, legacy journal gaps, cap/pace, stale evidence and duplicate suppression.
The implementation checkpoint may pass even when operational readiness remains
unknown. Production activation requires the operational evidence listed above.

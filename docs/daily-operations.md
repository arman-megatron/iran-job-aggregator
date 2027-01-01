# Daily operations

## Supply and selection (A01–05, A19, E13, H02–05)

Keep source observations private, including zero-yield reviews. For each
completed review keep the source_coverage review object and the matching
source_attempt_audit attempts object. A local day file is a JSON array with
one object per review. Each object has four fields.

| Field | Contract |
|---|---|
| id | Positive integer unique within the UTC date. Repeated inputs are errors. |
| review | The original 11-source coverage object, including rejection counts. |
| attempts | Direct attempts by source, including inaccessible originals. |
| selected | Subset of source keys mapped to counts selected after handoff. Empty object for none. |

Run from the checkout in PowerShell with a private file outside Git.

```powershell
python -m tools.daily_metrics --day $utcDate --reviews $privateReviews
```

Compare attempts, readable originals, verified observations and selections.
The ratio accepted_per_attempt is undefined without direct attempts. Blocked
access and search-only observations are retained. The file cannot prove
identity uniqueness, coverage, or successful publication. Do not rank sources
on small samples. Follow the [playbook](editorial-source-playbook.md) for
source rotation, dated evidence and direct-attempt budgets.

## Journal evidence (F03, E02, E14, H02)

The existing watchdog adds one aggregate SELECT to its journal check. The
utc_journal field is null on query failure. Each successful observation covers
seven previous UTC dates and today's partial day, scoped to the production
destination by claim start. Invalid or out-of-range future dates appear in
unassigned. Counts contain no links, usernames, message IDs or destinations.

Use the latest successful snapshot per cohort, never sum hourly snapshots.
A retained claim is one row still in the journal. Released claims can be
absent. A confirmed row has a positive integer receipt and a completion at or
after its start. Compare confirmed with distinct_receipts within each day.
A discrepancy requires investigation. Equal counts cannot prove absence of
duplicate vacancies. Unresolved claims and invalid rows need separate review.
Never use this snapshot to retry. Check [paced events](paced-report.md)
separately. Only independently reconciled full cohorts belong in the
[seven-day report](mvp-stability-checkpoint.md). Missing counts stay null.

## Sealed recovery cycle (F05, F06, F09)

An authorized export job can invoke the following after closing a new local
capture and an independent synchronized reference, both from a quiesced
source. Set an explicit maximum age (1–1440 minutes) and a timezone-aware
capture timestamp from the export record. Use a protected, encrypted vault
outside Git, separate from the source. Never pass a database URL or token.
No task is installed and no credentials are read by this command.

```powershell
python -m tools.backup_cycle --reference $reference --export $exportFile --vault $vault --captured-at $captureTime --max-age-minutes $ageBudget
```

The command creates a new timestamped folder exclusively. It verifies the
backup, restores to a new file and compares both captures with the restored
schema and rows including pending sends. Inspect completed.json only after
exit code zero. Preserve failed folders privately for investigation. Never
overwrite a previous run or reuse its files as a fresh export. This does
not automate the remote capture, establish provenance or manage retention.
Apply the [operator checks](backup-recovery.md) before considering any
production switch. Never connect the isolated restore to a publisher.

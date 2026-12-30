# Daily publication report — E14 (offline snapshot)

This report supports the infrastructure/operations checkpoint without modifying the
existing scheduler, publication journal or destination. It is an offline
diagnostic against a private, standalone SQLite file or the verified backup
bundle defined in [F05/F06](backup-recovery.md). It never connects to Turso or
Telegram, claims jobs, retries, or writes database rows.

Run from the repository root in an environment with Python 3.13 and the IANA
Asia/Tehran timezone data available. On a Windows workstation without system
IANA data, install the `tzdata` Python dependency in the local environment
before running this optional tool. No new runtime or cloud dependency is needed.

```powershell
python -m tools.publication_report --bundle $bundle --day 2026-12-30
python -m tools.publication_report --source $restored --day 2026-12-30
```

By default the journal counts cover all recorded destinations. For a production
slice only, use the existing privately configured environment variable:

```powershell
python -m tools.publication_report --bundle $bundle --day 2026-12-30 --production-only
```

The latter requires `TELEGRAM_PRODUCTION_CHAT_ID` in the local environment.
Do not place destination IDs, credentials or private paths in public issues or
logs. The report contains only labels, its requested Tehran date and counts;
it never echoes the selected destination, file path, database content or
credential. A verified bundle is preferable to a copied live SQLite file. The
tool checks the snapshot for sidecars and changes during the read. Do not
direct it at a live or concurrently modified database.

## Interpretation

| Field | Meaning |
| --- | --- |
| confirmed_sent_on_day | Journal-confirmed sends completed within the requested Asia/Tehran calendar date |
| confirmed_sent_snapshot | All confirmed sends in the selected destination scope at the snapshot boundary |
| confirmed_sent_unknown_day | Confirmed rows with unusable completion timestamps, excluded from day totals |
| unresolved_started_on_day | Claims still unresolved in the snapshot that started within the requested date and destination scope |
| unresolved_snapshot / unresolved_unknown_day | Current uncertain claims in scope and those without interpretable start day |
| global_unresolved_snapshot | All uncertain claims, regardless of destination; the current sender blocks on any unresolved claim |
| global_legacy_published_without_journal | Published flags without a journal row, whose day and destination are unknown |
| global_unpublished_without_journal_snapshot | All unpublished rows without a claim, including expired and ineligible rows |
| global_jobs_snapshot | Number of retained job rows, all sources |

The journal records the latest claim state and is not an immutable event history.
A historical report cannot reconstruct claims already completed or released
today, publication throughput beyond the export boundary, or the real state of
the Telegram channel. Midnight is determined from stored UTC timestamps
converted to Asia/Tehran, not the workstation's local timezone. The output
does not represent the live eligible publication queue. Legacy flags do not
count as confirmed messages on any date. An undated journal row or uncertainty
requires review and never authorizes a resend.

## Operational gate

F05/F06 tests prove offline tooling on synthetic data. This report does not
prove that an actual fresh production backup was obtained or reconciled.
Before interpreting a production slice, use the runbook to verify that the
private snapshot is current and reconcile the latest journal entries against
the channel. Keep the snapshot and any real report in approved private
storage, not GitHub or public test fixtures. No recurring report, migration,
production integration or cap decision is introduced by this checkpoint.

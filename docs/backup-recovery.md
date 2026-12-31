# Database backup and isolated restore (F05 / F06)

## Status and scope

The offline tool and synthetic recovery exercise preserve the SQLite database,
including jobs, curated card JSON, exact source identities, fingerprint indexes,
published flags and the publication journal. No schema migration, credentials,
Telegram requests, workflow schedule changes or production writes are involved.

The production Turso backup and separate restore still require an authorized
operator. Do not mark F05/F06 operationally complete or change production
schema merely because local tests pass. Backups and restored databases contain
source and destination identifiers and potentially recruitment contact data.
Keep them in private, access-controlled storage outside the repository and
public/synced folders. Do not upload them to GitHub Actions artifacts, chat,
or GitHub Releases. The tool does not encrypt data or manage remote retention;
use an encrypted local volume and an approved independent backup location.

## Offline sequence

The tool uses the SQLite online backup API to copy committed contents, including
WAL data, rather than copying the live source file alone. It writes one standalone
snapshot plus a manifest containing a checksum, creation timestamp and aggregate
counts. Verification checks the checksum, SQLite integrity, foreign keys,
required tables/columns and the consistency of sent/uncertain journal rows.
Legacy published rows lacking a journal entry are counted separately.

Use a new private directory on your computer. Commands below are PowerShell
examples, run from the project root after obtaining the current code. Choose
the source file you actually intend to protect.

```powershell
$private = Join-Path $env:LOCALAPPDATA "IranJobAggregator\recovery"
New-Item -ItemType Directory -Force $private | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss")
$bundle = Join-Path $private "backup-$stamp"
$restored = Join-Path $private "restore-$stamp.sqlite3"
python -m tools.database_backup create --source .\jobs.db --bundle $bundle
python -m tools.database_backup verify --bundle $bundle
python -m tools.database_backup restore --bundle $bundle --destination $restored
```

All three commands should return status verified with equal counts. A restore
must use a new filename (existing destination, bundle and sidecars are refused).
If a command fails, keep the original and the incomplete private files separate;
investigate before retrying with new paths. Do not use partial output.

The checksum detects corruption, not an attacker who can replace both snapshot
and manifest. The backup creation time is local snapshot time and does not
prove the freshness of a previously exported cloud database.

Run the recovery tests with synthetic data:

```powershell
python -m unittest discover -s tests -p test_database_backup.py -v
```

The exercise checks identical rows and schema, committed WAL data, duplicate
detection after recovery, preservation of a sent attempt and an unresolved
attempt, rejection of tampering, and no overwrite. It never calls Telegram or
uses production credentials.

## Production export and drill

Current provider reference: [Turso db export](https://docs.turso.tech/cli/db/export).
The export is a database snapshot and may lag the latest writes. Use the
provider's documented synchronization method to ensure freshness before a
migration. Never assume a successful export contains the latest journal entry.

1. Inspect the latest collector/health runs and independently record the
   last confirmed publication and any unresolved claim. For a migration or
   recovery, stop publishing and wait for every active cycle to finish;
   do not release an unresolved attempt based on a backup.
2. On the authorized operator's workstation, authenticate with the provider's
   CLI using its normal account flow. Confirm account, organization, source
   database and available storage/retention. Check `turso db export --help`.
   No new Turso service, instance or paid plan is required for the local drill.
3. Export into an access-controlled folder with a new filename (no overwrite).
   Example, with the actual authorized database name substituted privately:

   ```powershell
   $dbName = Read-Host "Authorized Turso database name"
   $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss")
   $bundle = Join-Path $private "production-backup-$stamp"
   $restored = Join-Path $private "production-restore-$stamp.sqlite3"
   $export = Join-Path $private "export-$stamp.sqlite3"
   turso db export $dbName --output-file $export
   python -m tools.database_backup create --source $export --bundle $bundle
   python -m tools.database_backup verify --bundle $bundle
   python -m tools.database_backup restore --bundle $bundle --destination $restored
   ```

4. Verify freshness against the quiesced source after any necessary sync.
   Compare the jobs and publication_attempts table contents (including all
   IDs, publication states, message IDs and completion timestamps) privately
   against the restored file. At minimum compare counts per state and the last
   confirmed publication time, but matching aggregates alone do not prove
   identical data. Record the UTC capture time, database snapshot checksum,
   counts, elapsed restore time and whether all rows were reconciled.
   Keep the evidence private. A stale snapshot fails the migration gate.
5. Keep the verified bundle durably in approved private storage. Exercise
   recovery on the isolated file only. Do not run a publisher or attach the
   production Telegram destination to a restored database. A local restore
   does not verify replacement of a remote Turso instance.
6. If actual disaster recovery is required, use the provider's supported
   restore or import to a separate database after confirming plan limits.
   Reconcile its journal with the destination independently before switching
   any credentials or resuming publication. A send that occurred after the
   backup boundary may be missing in the recovered journal; never blindly
   replay such rows. Switching production and destroying or overwriting
   databases are separate operator decisions.

## Acceptance gate

| Check | Evidence required |
| --- | --- |
| F05 backup implementation | Offline snapshot, manifest, integrity checks, tests |
| F06 restore implementation | New isolated SQLite file, identical rows, journal and replay guard |
| F05 production | Fresh, verified backup kept in approved private storage |
| F06 production | Isolated recovery of that backup with source/journal reconciliation |

Only the implementation checks are demonstrated by the automated tests.
The production checks are separate and must be recorded before database
migrations or persistent moderation/queue changes. Continue taxonomy design
on sample data if needed while awaiting the operational checkpoint.

See also [MVP stability checkpoints](mvp-stability-checkpoint.md) for the later offline integration and outstanding production gates.

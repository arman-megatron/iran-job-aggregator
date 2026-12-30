# Local recovery evidence rehearsal (F05 / F06)

A successful backup and isolated restore are not sufficient to prove that a cloud
export was fresh. This offline reconciliation step complements
[the backup runbook](backup-recovery.md) before any migration to production.
It checks that a separately captured, sealed local export matches all restored
`jobs` and `publication_attempts` rows, including message metadata and unresolved
claims. Comparing counts alone could miss a changed row.

## Run on an authorized workstation

Use the existing backup tool and a private, approved, encrypted storage
location, outside the repository or public/synced directories. After an
operator has independently obtained a local SQLite export using their approved
production procedure, and confirmed it is static, fully checkpointed and has
no active writer or sidecar journal files, run the following PowerShell sequence.
A local synthetic test database may instead be used to rehearse the procedure.
Never treat synthetic data as production evidence.

```powershell
# Variables from the backup runbook: $private, $export
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss")
$bundle = Join-Path $private "backup-$stamp"
$restored = Join-Path $private "restored-$stamp.sqlite3"
$receipt = Join-Path $private "reconciliation-$stamp.json"
python -m tools.database_backup create --source $export --bundle $bundle
python -m tools.database_backup verify --bundle $bundle
python -m tools.database_backup restore --bundle $bundle --destination $restored
python -m tools.recovery_reconcile --source $export --bundle $bundle --restored $restored --receipt $receipt
```

Stop if any command fails; keep the original export and existing backup. The
receipt is created exclusively after reconciliation passes. It stays private:
never put it, the export, snapshot, restored copy or real evidence in GitHub,
CI artifacts, messaging apps or a public file library. The tool does not enforce
approved storage locations or encrypt files; that is the operator's responsibility.

## What the receipt establishes

- The existing bundle passes its checksum, integrity, schema and journal checks.
- The isolated restored file is byte-identical to the verified snapshot; it is
  not the original export, bundle file or a hard-link alias.
- The exact schema and every row of both supported tables match the separate
  local export (including SQLite value types) using their stable primary keys.
  Unknown table layouts are deliberately rejected for manual review.
- Files are checked for sidecars and changes during the comparison. The input
  must be static; this is not a concurrency lock or a live database snapshot.
- The private receipt includes hashes, counts and timing, not row contents,
  file paths, destination identifiers, message IDs, credentials or contact data.
  Uncertain attempts remain uncertain; this tool does not release or replay them.

A receipt always records `source_freshness: not_verified`,
`production_recovery: not_verified` and `production_change_authorized: false`.
It cannot establish production identity, quiescence, completeness, remote export
freshness, independently observed destination delivery or replacement of a remote
Turso instance. It cannot detect an attacker replacing all input files and
receipts. The operator must independently verify these production conditions,
reconcile the destination and retain the evidence securely. Never set production
flags based on this local receipt. No Telegram requests, cloud network calls,
production writes, schema migrations or environment changes occur.

The expected output is `Local reconciliation verified. Production checks remain
pending.` A nonzero exit indicates failure; it is not permission to overwrite
or use a mismatched copy.

## Synthetic acceptance checks

```powershell
python -m unittest discover -s tests -p test_recovery_reconcile.py -v
```

The regression suite exercises a sent attempt and an unresolved claim; a
same-count but changed message ID, schema change, tampered restore, sidecar or
file alias is rejected. It also checks exclusive receipt creation, no output
receipt on mismatch, and absence of identifying data in the CLI output.

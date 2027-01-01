# Owner-run Turso recovery check on Windows

This optional tool runs locally in Linux or WSL. It uses your authenticated
Turso CLI to export one database and mint a read-only token (15 minutes by default) for
comparison. It never gives an assistant access to your account. The CLI
session itself has broader permissions. No token is printed or stored by
the script. Do not enable tracing or share a terminal transcript.

## Prepare

Use a private machine with encrypted storage. Confirm permission to export
the entire database and store it locally. Allow room for at least three
copies. The vault must be outside Git and any synced folder. Select a quiet
window with writers quiesced. This tool does not pause workers. Do not turn
off production or change schedules just to run it.

In Windows PowerShell, check WSL and prepare a separate checkout. Stop if
any command fails. Use a fresh directory name if the worktree already exists.

```powershell
wsl --status
Set-Location 'E:\job\projects\iran-job-aggregator'
git status --short
git fetch origin main
git worktree add --detach ..\ija-recovery-check origin/main
wsl
```

Inside WSL, use Python 3.11 or newer with venv and the official
[Turso CLI for Windows](https://docs.turso.tech/cli/installation).
Use a new private folder on the Linux filesystem. Do not reuse the Windows
virtual environment. Commands below assume the default E: drive mapping.

```bash
cd /mnt/e/job/projects/ija-recovery-check
python3 --version
turso --version
umask 077
mkdir -m 700 "$HOME/ija-private"
python3 -m venv "$HOME/ija-private/venv"
source "$HOME/ija-private/venv/bin/activate"
python -m pip install -r requirements-cloud.txt
turso auth login
turso db list
```

Confirm the production database name and organization privately.
Replace YOUR_DATABASE with the name, never a URL or token.

```bash
python -m tools.private_turso_check --database YOUR_DATABASE --vault "$HOME/ija-private"
```

If the CLI rejects 15m and your policy permits a one-day read-only credential,
append `--token-lifetime 1d` to the command. The token can remain valid for
24 hours after issuance even if the check fails. The tool never extends the
lifetime automatically. A new invocation creates a separate export and restore.

## Interpret

Only share the final five-field JSON if appropriate. No raw export, URL,
account information, token, manifest, job data or terminal screenshot is needed.

- local_restore_equal means the isolated restore matched the exported schema
  and rows. The [CLI export](https://docs.turso.tech/cli/db/export) can lag.
- live_comparison_equal means the schema and ordered job and journal records
  matched read-only queries during the check. The queries are not an atomic
  snapshot. Concurrent activity can invalidate the comparison.
- unresolved counts claims awaiting reconciliation. Never resend these.
- restore_seconds measures the isolated restore only.
- release_authorized stays false. Complete [operator checks](backup-recovery.md)
  before any migration. Confirm the selected database and destination independently.

On failure retain the private folder for investigation. A failure grants no
permission to overwrite, replay or activate a queue. The check does not set
retention or provision an independent off-site backup. The CLI token option
is documented [here](https://docs.turso.tech/cli/db/tokens/create).

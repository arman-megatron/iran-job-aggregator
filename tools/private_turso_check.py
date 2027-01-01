"""Owner-run Turso export, isolated restore and read-only comparison. No publishing."""
import argparse
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
from urllib.parse import urlsplit

from tools.backup_cycle import private
from tools.database_backup import digest, read_only
from tools.recovery_drill import drill


def cli(*args):
    return subprocess.run(["turso", *args], stdin=subprocess.DEVNULL,
                          capture_output=True, check=True, timeout=300,
                          text=True).stdout.strip()


def compare_live(remote, restored):
    """Bound each remote response. Reject truncation and wrong SQLite types."""
    before = digest(restored)
    with closing(read_only(restored)) as local:
        schema = "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name"
        if local.execute(schema).fetchall() != remote.execute(schema).fetchall():
            raise ValueError("Schema mismatch")
        for table, key in (("jobs", "id"), ("publication_attempts", "job_id")):
            count = f"SELECT COUNT(*) FROM {table}"
            total = local.execute(count).fetchone()[0]
            if remote.execute(count).fetchone()[0] != total:
                raise ValueError("Count mismatch")
            for offset in range(0, total, 100):
                sql = f"SELECT * FROM {table} ORDER BY {key} LIMIT 100 OFFSET {offset}"
                left, right = local.execute(sql).fetchall(), remote.execute(sql).fetchall()
                if left != right or any(type(a) is not type(b) for x, y in zip(left, right)
                                        for a, b in zip(x, y)):
                    raise ValueError("Row mismatch")
            if remote.execute(count).fetchone()[0] != total:
                raise ValueError("Source changed")
    if digest(restored) != before:
        raise ValueError("Restore changed")


def restore_export(export, bundle, restored):
    """Checkpoint a disposable copy of a closed CLI export, never the originals."""
    wal = Path(str(export) + "-wal")
    if any(os.path.lexists(str(export) + suffix) for suffix in ("-log", "-journal", "-shm")):
        raise ValueError("Unsupported or active export")
    inputs = [export, wal] if os.path.lexists(wal) else [export]
    if any(p.is_symlink() or not p.is_file() for p in inputs):
        raise ValueError("Expected regular files")
    before = [digest(p) for p in inputs]
    with tempfile.TemporaryDirectory(dir=export.parent) as tmp:
        staged = Path(tmp) / "copy.db"
        shutil.copyfile(export, staged)
        size = wal.stat().st_size if wal in inputs else 0
        if size:
            shutil.copyfile(wal, str(staged) + "-wal")
        with closing(sqlite3.connect(staged)) as db:
            if size:
                page_size = db.execute("PRAGMA page_size").fetchone()[0]
                busy, frames, applied = db.execute("PRAGMA wal_checkpoint(FULL)").fetchone()
                # Closed CLI exports must contain only complete committed frames.
                if (busy or frames <= 0 or frames != applied
                        or size != 32 + frames * (page_size + 24)):
                    raise ValueError("Incomplete WAL checkpoint")
            if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                raise ValueError("Could not seal copy")
        result = drill(staged, bundle, restored)
    if before != [digest(p) for p in inputs] or os.path.lexists(wal) != (wal in inputs):
        raise ValueError("Export changed during verification")
    return result


def comparison_token(database, lifetime):
    if lifetime not in ("15m", "1d"):
        raise ValueError("Unsupported token lifetime")
    return cli("db", "tokens", "create", database, "--read-only", "--expiration", lifetime)


def run(database, vault, *, progress=None, token_lifetime="15m"):
    def stage(name):
        if progress is not None:
            progress.append(name)

    stage("setup")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", database):
        raise ValueError("Invalid database name")
    vault = private(vault)
    if os.name != "posix" or vault.stat().st_uid != os.getuid() or vault.stat().st_mode & 0o077:
        raise ValueError("Use an owner-only directory on Linux or WSL")
    import libsql
    stage("database lookup")
    url = cli("db", "show", "--url", database)
    parsed = urlsplit(url)
    if (parsed.scheme not in {"libsql", "https"} or not parsed.hostname
            or not re.fullmatch(r"[a-z0-9.-]+\.turso\.io", parsed.hostname)
            or parsed.netloc != parsed.hostname or parsed.query or parsed.fragment
            or parsed.path not in ("", "/") or any(c.isspace() for c in url)):
        raise ValueError("Unexpected database location")
    root = Path(tempfile.mkdtemp(prefix="recovery-", dir=vault))
    export, restored = root / "export.db", root / "isolated.db"
    stage("export")
    cli("db", "export", database, "--output-file", str(export))
    stage("SQLite checkpoint and restore")
    result = restore_export(export, root / "backup", restored)
    stage("read-only token")
    token = comparison_token(database, token_lifetime)
    if not token or any(c.isspace() for c in token):
        raise ValueError("Invalid CLI output")
    stage("live comparison")
    with closing(libsql.connect(database=url, auth_token=token)) as db:
        compare_live(db, restored)
    return dict(local_restore_equal=result["jobs_and_journal_rows_equal"],
                live_comparison_equal=True, unresolved=result["counts"]["uncertain_attempts"],
                restore_seconds=result["restore_seconds"], release_authorized=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--database", required=True)
    parser.add_argument("--vault", type=Path, required=True)
    parser.add_argument("--token-lifetime", choices=("15m", "1d"), default="15m",
                        help="Read-only comparison token. 1d explicitly permits 24 hours.")
    args = parser.parse_args()
    progress = ["setup"]
    previous = os.umask(0o077)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            result = run(args.database, args.vault, progress=progress,
                         token_lifetime=args.token_lifetime)
    except Exception:
        parser.exit(1, f"Private verification incomplete at {progress[-1]}.\n")
    finally:
        os.umask(previous)
    print(json.dumps(result))


if __name__ == "__main__":
    main()

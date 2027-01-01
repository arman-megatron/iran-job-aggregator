"""Owner-run Turso export, isolated restore and read-only comparison. No publishing."""
import argparse
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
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


def run(database, vault):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", database):
        raise ValueError("Invalid database name")
    vault = private(vault)
    if os.name != "posix" or vault.stat().st_uid != os.getuid() or vault.stat().st_mode & 0o077:
        raise ValueError("Use an owner-only directory on Linux or WSL")
    import libsql
    url = cli("db", "show", "--url", database)
    parsed = urlsplit(url)
    if (parsed.scheme not in {"libsql", "https"} or not parsed.hostname
            or not re.fullmatch(r"[a-z0-9.-]+\.turso\.io", parsed.hostname)
            or parsed.netloc != parsed.hostname or parsed.query or parsed.fragment
            or parsed.path not in ("", "/") or any(c.isspace() for c in url)):
        raise ValueError("Unexpected database location")
    root = Path(tempfile.mkdtemp(prefix="recovery-", dir=vault))
    export, restored = root / "export.db", root / "isolated.db"
    cli("db", "export", database, "--output-file", str(export))
    result = drill(export, root / "backup", restored)
    token = cli("db", "tokens", "create", database, "--read-only", "--expiration", "15m")
    if not token or any(c.isspace() for c in token):
        raise ValueError("Invalid CLI output")
    with closing(libsql.connect(database=url, auth_token=token)) as db:
        compare_live(db, restored)
    return dict(local_restore_equal=result["jobs_and_journal_rows_equal"],
                live_comparison_equal=True, unresolved=result["counts"]["uncertain_attempts"],
                restore_seconds=result["restore_seconds"], release_authorized=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--database", required=True)
    parser.add_argument("--vault", type=Path, required=True)
    args = parser.parse_args()
    previous = os.umask(0o077)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            result = run(args.database, args.vault)
    except Exception:
        parser.exit(1, "Private verification incomplete. Check CLI, vault and source consistency.\n")
    finally:
        os.umask(previous)
    print(json.dumps(result))


if __name__ == "__main__":
    main()

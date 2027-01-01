"""One unattended, offline recovery cycle from two operator-sealed captures."""
import argparse
from datetime import datetime, UTC, timedelta
import json
from pathlib import Path
import sqlite3

from tools.restore_check import check


def private(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("No symbolic links")
    path = path.resolve(strict=True)
    if any((p / ".git").exists() for p in (path, *path.parents)):
        raise ValueError("Keep recovery inputs and output outside Git")
    return path


def cycle(reference, export, vault, *, captured_at, max_age_minutes, now):
    if (type(max_age_minutes) is not int or not 1 <= max_age_minutes <= 1440
            or captured_at.utcoffset() is None or now.utcoffset() is None):
        raise ValueError("Use explicit capture time and age budget")
    captured_at = captured_at.astimezone(UTC)
    age = now.astimezone(UTC) - captured_at
    if not timedelta() <= age <= timedelta(minutes=max_age_minutes):
        raise ValueError("Capture outside permitted age")
    reference, export, vault = map(private, (reference, export, vault))
    if not vault.is_dir() or reference.samefile(export):
        raise ValueError("Independent files and private vault required")
    # Exclusive directory also prevents a second worker replacing a failed drill.
    root = vault / captured_at.strftime("capture-%Y%m%dT%H%M%S%fZ")
    root.mkdir(mode=0o700)
    verified = check(reference, export, root / "backup", root / "isolated.sqlite3")
    result = dict(verified, declared_capture_utc=captured_at.isoformat(),
                  declared_age_seconds=int(age.total_seconds()))
    with (root / "completed.json").open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("reference", "export", "vault"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--captured-at", required=True)
    parser.add_argument("--max-age-minutes", required=True, type=int)
    args = parser.parse_args()
    try:
        args.captured_at = datetime.fromisoformat(args.captured_at)
        result = cycle(**vars(args), now=datetime.now(UTC))
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError):
        parser.exit(1, "Recovery incomplete. Inspect private inputs and retained files.\n")
    print(json.dumps({key: result[key] for key in
                      ("reference_matches", "schema_equal", "jobs_and_journal_rows_equal",
                       "production_recovery_verified", "release_authorized")}))


if __name__ == "__main__":
    main()

"""Offline recovery drill with a separate sealed reference from a quiesced source.

Example: python -m tools.restore_check --reference current.db --export export.db
         --bundle new-private-bundle --destination new-restore.db
Keep all paths private, outside Git. The operator must independently establish
the reference's origin, synchronization and freshness. No network or publisher.
"""
import argparse
import json
from pathlib import Path
import sqlite3

from tools.database_backup import digest, standalone
from tools.recovery_drill import drill
from tools.recovery_reconcile import reconcile


def check(reference, export, bundle, destination):
    """Reject internally consistent but stale exports that diverge from a reference."""
    reference, export = Path(reference), Path(export)
    for path in (reference, export):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Sealed local files required.")
        standalone(path)
    if reference.samefile(export):
        raise ValueError("Independent reference required.")
    before = digest(reference), digest(export)
    result = drill(export, bundle, destination)
    # Strictly compare values AND SQLite types against both captures.
    for source, expected in zip((reference, export), before):
        receipt = reconcile(source, bundle, destination)
        if receipt["source_sha256"] != expected:
            raise ValueError("Input changed during recovery.")
    for path, expected in zip((reference, export), before):
        standalone(path)
        if digest(path) != expected:
            raise ValueError("Input changed during recovery.")
    return {**result, "reference_matches": True,
            "operator_checks_pending": receipt["operator_checks_pending"],
            "checked_utc": receipt["checked_utc"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("reference", "export", "bundle", "destination"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = check(**vars(args))
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
        parser.exit(1, "Restore check failed. Keep files isolated and investigate privately.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

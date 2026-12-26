"""Explicit local SQLite or remote libSQL connection, with safe cloud errors."""

import os
import re
import sqlite3
from contextlib import contextmanager, closing
from urllib.parse import urlsplit


CLOUD_DB = "turso"


def cloud_credentials():
    url = os.getenv("TURSO_DATABASE_URL", "")
    token = os.getenv("TURSO_AUTH_TOKEN", "")
    if not url or not token:
        raise sqlite3.OperationalError("Turso configuration is missing.")
    try:
        parts = urlsplit(url)
        valid = (
            parts.scheme in ("libsql", "https")
            and parts.hostname is not None
            and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.turso\.io", parts.hostname) is not None
            and parts.username is None and parts.password is None
            and parts.port in (None, 443)
            and parts.path in ("", "/")
            and not parts.query and not parts.fragment
            and not any(c.isspace() or ord(c) < 32 or c == "\\" for c in url)
            and not any(c.isspace() for c in token)
        )
    except ValueError:
        valid = False
    if not valid:
        raise sqlite3.OperationalError("Invalid Turso database configuration.")
    return url, token


@contextmanager
def database_connection(db_path):
    if db_path != CLOUD_DB:
        with closing(sqlite3.connect(db_path)) as db:
            yield db
        return

    url, token = cloud_credentials()
    try:
        import libsql
    except ImportError:
        raise sqlite3.OperationalError("Install requirements-cloud.txt for Turso.") from None

    db = None
    try:
        db = libsql.connect(database=url, auth_token=token)
        yield db
    except Exception:
        # Remote driver errors may embed URLs or other sensitive details.
        if db is not None:
            try:
                db.rollback()
            except Exception:
                pass
        raise sqlite3.OperationalError("Turso database operation failed.") from None
    finally:
        if db is not None:
            try:
                db.close()
            except Exception:
                pass

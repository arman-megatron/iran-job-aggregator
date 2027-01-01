"""Sprint 10: single-destination SQLite rehearsal, synthetic records only.

No production storage adapter, credentials, publisher, or retry path. A claim
represents a simulated send. Its durable marker survives missing acknowledgements.
"""

from contextlib import closing, contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
import sqlite3

from publishers.queue_plan import QueueCandidate, plan_queue
from publishers.release_policy import ReleasePolicy


def _utc(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("An aware timestamp is required")
    return value.astimezone(UTC)


class QueueRehearsal:
    def __init__(self, directory):
        self.path = Path(directory).resolve() / "synthetic-queue.sqlite"

    def initialize(self):
        """Create once. Restart by constructing the object without initializing."""
        self.path.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE control (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    paused INTEGER NOT NULL CHECK(paused IN (0,1))
                );
                INSERT INTO control VALUES(1,0);
                CREATE TABLE quarantine (
                    candidate TEXT PRIMARY KEY NOT NULL,
                    reason TEXT NOT NULL CHECK(reason IN ('uncertain','rate_limit','rejected')),
                    recorded TEXT NOT NULL,
                    FOREIGN KEY(candidate) REFERENCES simulated_sends(candidate)
                );
                CREATE TABLE observations (
                    candidate TEXT NOT NULL, queued TEXT NOT NULL,
                    expiry TEXT, reviewed TEXT, verified INTEGER NOT NULL
                );
                CREATE TABLE simulated_sends (
                    candidate TEXT PRIMARY KEY NOT NULL,
                    cycle TEXT NOT NULL UNIQUE,
                    started TEXT NOT NULL,
                    confirmed TEXT,
                    receipt INTEGER UNIQUE,
                    CHECK ((confirmed IS NULL) = (receipt IS NULL))
                );
                CREATE UNIQUE INDEX single_inflight
                    ON simulated_sends ((1)) WHERE confirmed IS NULL;
                COMMIT;
            """)

    @contextmanager
    def _transaction(self):
        # Never silently create an empty journal after a missing-file restart.
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    def observe(self, candidates):
        with self._transaction() as db:
            for row in candidates:
                if not isinstance(row, QueueCandidate):
                    raise ValueError("Expected QueueCandidate")
                db.execute("INSERT INTO observations VALUES (?, ?, ?, ?, ?)", (
                    row.candidate_id, row.queued_at.isoformat(),
                    row.expires_on_utc.isoformat() if row.expires_on_utc else None,
                    row.reviewed_on_utc.isoformat() if row.reviewed_on_utc else None,
                    int(row.facts_verified),
                ))

    def set_paused(self, paused):
        """Persistent synthetic stop. In-flight records must remain reconcilable."""
        if type(paused) is not bool:
            raise ValueError("Explicit stop state required")
        with self._transaction() as db:
            if db.execute("UPDATE control SET paused=? WHERE singleton=1", (paused,)).rowcount != 1:
                raise ValueError("Missing control state")

    def quarantine(self, cycle, candidate, reason, now):
        """Record one simulated failure. No release, timeout or automatic retry."""
        if reason not in ("uncertain", "rate_limit", "rejected"):
            raise ValueError("Invalid reason")
        stamp = _utc(now).isoformat()
        with self._transaction() as db:
            changed = db.execute("""
                INSERT INTO quarantine(candidate, reason, recorded)
                SELECT candidate, ?, ? FROM simulated_sends
                WHERE cycle=? AND candidate=? AND started<=? AND confirmed IS NULL
                ON CONFLICT(candidate) DO NOTHING
            """, (reason, stamp, cycle, candidate, stamp))
            if changed.rowcount != 1:
                raise ValueError("No matching new unresolved claim")

    def safety_snapshot(self):
        with self._transaction() as db:
            paused = db.execute("SELECT paused FROM control WHERE singleton=1").fetchone()
            rows = db.execute("""
                SELECT COALESCE(q.reason, 'unclassified'), COUNT(*)
                FROM simulated_sends s LEFT JOIN quarantine q USING(candidate)
                WHERE s.confirmed IS NULL GROUP BY 1
            """).fetchall()
            return dict(paused=paused != (0,), unresolved=sum(n for _, n in rows),
                        reasons=dict(rows), retry_authorized=False)

    def claim(self, cycle, policy, now):
        """Re-evaluate policy and reserve one identity under one writer lock."""
        now = _utc(now)
        if not isinstance(cycle, str) or not cycle.strip() or cycle != cycle.strip():
            raise ValueError("Explicit cycle ID required")
        if not isinstance(policy, ReleasePolicy) or policy.min_gap_minutes < 15:
            raise ValueError("A policy with at least 15 minutes between sends is required")
        with self._transaction() as db:
            if db.execute("SELECT paused FROM control WHERE singleton=1").fetchone() != (0,):
                return None
            if db.execute("SELECT 1 FROM simulated_sends WHERE cycle=?", (cycle,)).fetchone():
                return None
            history = db.execute("SELECT candidate, confirmed FROM simulated_sends").fetchall()
            candidates = (
                QueueCandidate(key, datetime.fromisoformat(queued),
                               date.fromisoformat(expiry) if expiry else None,
                               date.fromisoformat(reviewed) if reviewed else None,
                               bool(verified))
                for key, queued, expiry, reviewed, verified in db.execute(
                    "SELECT candidate, queued, expiry, reviewed, verified FROM observations"
                )
            )
            plan = plan_queue(
                policy, now=now, candidates=candidates,
                confirmed_sends=[datetime.fromisoformat(ts) for _, ts in history if ts],
                confirmed_candidate_ids=[key for key, ts in history if ts],
                unresolved_publication=any(ts is None for _, ts in history),
            )
            key = plan.selected_candidate_id
            if key is not None:
                db.execute("""
                    INSERT INTO simulated_sends (candidate, cycle, started)
                    VALUES (?, ?, ?)
                """, (key, cycle, now.isoformat()))
            return key

    def acknowledge(self, cycle, candidate, receipt, now):
        """Only positive, distinct simulated receipts may resolve an exact claim."""
        if type(receipt) is not int or receipt <= 0:
            raise ValueError("Unknown outcome: keep the claim unresolved")
        with self._transaction() as db:
            updated = db.execute("""
                UPDATE simulated_sends SET confirmed = ?, receipt = ?
                WHERE cycle = ? AND candidate = ? AND confirmed IS NULL AND started <= ?
                AND NOT EXISTS (SELECT 1 FROM quarantine q
                    WHERE q.candidate=simulated_sends.candidate AND q.recorded > ?)
            """, (_utc(now).isoformat(), receipt, cycle, candidate, _utc(now).isoformat(), _utc(now).isoformat()))
            if updated.rowcount != 1:
                raise ValueError("No matching unresolved claim at this instant")

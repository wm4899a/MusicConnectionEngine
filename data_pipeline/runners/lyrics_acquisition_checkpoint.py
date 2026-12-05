"""Persistent checkpoint for deferred lyrical acquisition candidates."""

import sqlite3
from contextlib import closing
from pathlib import Path


class AcquisitionCheckpoint:

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS deferred_candidates (
                    source_id TEXT PRIMARY KEY,
                    recording_id INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    recorded_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def excluded_ids(self):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""
                SELECT source_id
                FROM deferred_candidates
            """).fetchall()

        return [row[0] for row in rows]

    def defer(self, source_id, recording_id, reason):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                INSERT INTO deferred_candidates (
                    source_id, recording_id, reason
                )
                VALUES (?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    reason = excluded.reason
            """, (str(source_id), recording_id, reason))

    def summary(self):
        with closing(sqlite3.connect(self.path)) as db:
            return dict(db.execute("""
                SELECT reason, COUNT(*)
                FROM deferred_candidates
                GROUP BY reason
                ORDER BY reason
            """).fetchall())

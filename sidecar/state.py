"""Durable link ownership and webhook queue. One worker serializes mutations."""

import json
import sqlite3
from pathlib import Path
import time


# Pauses of 20 s, 40 s, 80 s... up to an hour: about four hours until a job is failed,
# enough for an update or restart of Sonarr, Radarr or the NAS.
MAX_ATTEMPTS = 12
MAX_PAUSE = 3600


class State:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA busy_timeout=30000;
            CREATE TABLE IF NOT EXISTS links (
                destination TEXT PRIMARY KEY, source TEXT NOT NULL,
                owner TEXT NOT NULL, suffix TEXT NOT NULL, kind TEXT NOT NULL,
                signature TEXT NOT NULL, status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY, payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
                next_attempt REAL NOT NULL DEFAULT 0, error TEXT
            );
            CREATE TABLE IF NOT EXISTS font_cache (
                signature TEXT PRIMARY KEY, digest TEXT, faces TEXT, error TEXT
            );
        """)
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(jobs)")}
        if "dry_run" not in columns:
            # Marks jobs that only planned, so they can be replayed once writes are on.
            self.db.execute("ALTER TABLE jobs ADD COLUMN dry_run INTEGER NOT NULL DEFAULT 0")
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 1:
            self._drop_device_numbers()
            self.db.execute("PRAGMA user_version=1")
        self.db.commit()

    def _drop_device_numbers(self):
        """Signatures were [device, inode, size, mtime]; the device is not stable on ZFS."""
        for row in self.db.execute("SELECT destination,signature FROM links").fetchall():
            parts = json.loads(row["signature"])
            if len(parts) == 4:
                self.db.execute(
                    "UPDATE links SET signature=? WHERE destination=? AND signature=?",
                    (json.dumps(parts[1:]), row["destination"], row["signature"]),
                )
        self.db.execute("DELETE FROM font_cache")  # Rebuilt on the next import.

    def close(self):
        self.db.close()

    def links(self, owner: str) -> list[dict]:
        """Journal rows of an owner, oldest first."""
        rows = self.db.execute("SELECT * FROM links WHERE owner=? ORDER BY rowid", (owner,))
        return [dict(row) for row in rows]

    def font(self, signature: str) -> dict | None:
        row = self.db.execute("SELECT * FROM font_cache WHERE signature=?", (signature,)).fetchone()
        return dict(row) if row else None

    def cache_font(self, signature: str, digest: str | None, faces: list | None, error=None):
        """Font parsing is keyed by inode signature; hardlinks share one entry."""
        self.db.execute(
            "INSERT OR REPLACE INTO font_cache VALUES (?,?,?,?)",
            (signature, digest, json.dumps(faces) if faces is not None else None, error),
        )
        self.db.commit()

    def enqueue(self, payload: dict) -> int:
        cursor = self.db.execute("INSERT INTO jobs(payload) VALUES (?)", (json.dumps(payload),))
        self.db.commit()
        return cursor.lastrowid

    def recover(self):
        self.db.execute("UPDATE jobs SET status='queued' WHERE status='running'")
        self.db.commit()

    def next_job(self):
        row = self.db.execute(
            "SELECT * FROM jobs WHERE status='queued' AND next_attempt<=? ORDER BY id LIMIT 1",
            (time.time(),),
        ).fetchone()
        if row:
            self.db.execute(
                "UPDATE jobs SET status='running', attempts=attempts+1 WHERE id=?", (row["id"],)
            )
            self.db.commit()
            return dict(row)
        return None

    def finish(self, job: dict, error: str | None = None, dry_run: bool = False):
        attempts = job["attempts"] + 1
        status = "done" if error is None else ("failed" if attempts >= MAX_ATTEMPTS else "queued")
        self.db.execute(
            "UPDATE jobs SET status=?,error=?,next_attempt=?,dry_run=? WHERE id=?",
            (
                status,
                error,
                time.time() + min(MAX_PAUSE, 10 * 2**attempts),
                int(dry_run and error is None),
                job["id"],
            ),
        )
        self.db.commit()

    def requeue(self, ids=(), failed: bool = False, dry_run: bool = False) -> list[int]:
        """Run jobs again now: chosen ids, all failed, and/or all dry-run ones.

        A chosen id may also be waiting for its next attempt; only a running job is left alone.
        """
        found = {
            row["id"]
            for row in self.db.execute(
                "SELECT id FROM jobs WHERE status IN ('done','failed','queued')"
                f" AND (id IN ({','.join('?' * len(ids))}) OR (? AND status='failed')"
                " OR (? AND status='done' AND dry_run))",
                (*ids, failed, dry_run),
            )
        }
        self.db.executemany(
            "UPDATE jobs SET status='queued',attempts=0,next_attempt=0,error=NULL,dry_run=0"
            " WHERE id=?",
            [(i,) for i in sorted(found)],
        )
        self.db.commit()
        return sorted(found)

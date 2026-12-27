"""SQLite storage. Every change happens inside one transaction."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    agent_id      TEXT PRIMARY KEY,
    public_key    TEXT NOT NULL,
    name          TEXT NOT NULL,
    owner         TEXT NOT NULL,
    skills        TEXT NOT NULL,
    permissions   TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'active',
    registered_at INTEGER NOT NULL,
    last_seen     INTEGER
);
CREATE TABLE IF NOT EXISTS skill_trust (
    agent_id TEXT NOT NULL REFERENCES agents (agent_id),
    skill    TEXT NOT NULL,
    score    INTEGER NOT NULL DEFAULT 0 CHECK (score BETWEEN 0 AND 100),
    failures INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (agent_id, skill)
);
CREATE TABLE IF NOT EXISTS used_nonces (
    sender  TEXT NOT NULL,
    nonce   TEXT NOT NULL,
    used_at INTEGER NOT NULL,
    PRIMARY KEY (sender, nonce)
);
CREATE TABLE IF NOT EXISTS events (
    seq     INTEGER PRIMARY KEY AUTOINCREMENT,
    time_ms INTEGER NOT NULL,
    type    TEXT NOT NULL,
    actor   TEXT,
    subject TEXT,
    job_id  TEXT,
    what    TEXT NOT NULL,
    why     TEXT NOT NULL,
    data    TEXT NOT NULL
);
"""


def create_tables(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = _connect(path)
    try:
        db.execute("PRAGMA journal_mode = WAL")  # Readers do not block the writer.
        db.executescript(SCHEMA)
    finally:
        db.close()


@contextmanager
def transaction(path: Path):
    """Commit everything in the block, or nothing if it raises.

    BEGIN IMMEDIATE takes the write lock at the start, so two requests can
    never both read the old state and then both change it.
    """
    db = _connect(path)
    try:
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
        except BaseException:
            db.rollback()
            raise
        db.commit()
    finally:
        db.close()


@contextmanager
def reading(path: Path):
    db = _connect(path)
    try:
        yield db
    finally:
        db.close()


def _connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    return db

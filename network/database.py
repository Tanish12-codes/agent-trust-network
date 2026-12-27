"""SQLite storage. Every change happens inside one transaction."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

# Raise this number whenever the tables below change.
SCHEMA_VERSION = 7

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    agent_id      TEXT PRIMARY KEY,
    public_key    TEXT NOT NULL,
    name          TEXT NOT NULL,
    owner         TEXT NOT NULL,
    skills        TEXT NOT NULL,
    permissions   TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'active',
    pause_id      INTEGER,
    registered_at INTEGER NOT NULL,
    last_seen     INTEGER
);
CREATE TABLE IF NOT EXISTS skill_trust (
    agent_id TEXT NOT NULL REFERENCES agents (agent_id),
    skill    TEXT NOT NULL,
    score    INTEGER NOT NULL DEFAULT 0 CHECK (score BETWEEN 0 AND 100),
    failures INTEGER NOT NULL DEFAULT 0,
    approved INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (agent_id, skill)
);
CREATE TABLE IF NOT EXISTS jobs (
    number          INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id          TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL,
    chapter         TEXT NOT NULL,
    question_count  INTEGER NOT NULL,
    state           TEXT NOT NULL DEFAULT 'researching',
    reason          TEXT,
    created_at      INTEGER NOT NULL,
    waiting_since   INTEGER,
    researcher      TEXT,
    writer          TEXT,
    checker         TEXT,
    writer_attempts INTEGER NOT NULL DEFAULT 0,
    newcomer_turn   INTEGER NOT NULL DEFAULT 0,
    facts_message   TEXT,
    quiz_message    TEXT,
    verification    TEXT,
    concerns        TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS tasks (
    task_id     TEXT PRIMARY KEY,
    job_id      TEXT NOT NULL REFERENCES jobs (job_id),
    agent_id    TEXT NOT NULL REFERENCES agents (agent_id),
    kind        TEXT NOT NULL,
    state       TEXT NOT NULL,
    attempt     INTEGER NOT NULL,
    expires_at  INTEGER NOT NULL,
    invitation  TEXT,
    result_hash TEXT,
    halted      INTEGER NOT NULL DEFAULT 0
);
-- The database itself refuses a second open task for the same job.
CREATE UNIQUE INDEX IF NOT EXISTS one_open_task
    ON tasks (job_id) WHERE state IN ('offered', 'accepted');
-- The primary key means a job can change an agent's trust only once.
CREATE TABLE IF NOT EXISTS trust_changes (
    job_id   TEXT NOT NULL REFERENCES jobs (job_id),
    agent_id TEXT NOT NULL REFERENCES agents (agent_id),
    skill    TEXT NOT NULL,
    change   INTEGER NOT NULL,
    partner  TEXT,
    PRIMARY KEY (job_id, agent_id)
);
CREATE TABLE IF NOT EXISTS reviews (
    job_id   TEXT NOT NULL REFERENCES jobs (job_id),
    reviewer TEXT NOT NULL REFERENCES agents (agent_id),
    subject  TEXT NOT NULL REFERENCES agents (agent_id),
    rating   INTEGER NOT NULL,
    comment  TEXT NOT NULL,
    time     INTEGER NOT NULL,
    PRIMARY KEY (job_id, reviewer, subject)
);
-- Always exactly one row. stop_id is empty while the network is running.
CREATE TABLE IF NOT EXISTS network_state (
    only_row INTEGER PRIMARY KEY CHECK (only_row = 1),
    stop_id  INTEGER
);
INSERT OR IGNORE INTO network_state (only_row) VALUES (1);
CREATE TABLE IF NOT EXISTS used_nonces (
    sender  TEXT NOT NULL,
    nonce   TEXT NOT NULL,
    used_at INTEGER NOT NULL,
    PRIMARY KEY (sender, nonce)
);
CREATE TABLE IF NOT EXISTS events (
    seq       INTEGER PRIMARY KEY,
    time_ms   INTEGER NOT NULL,
    type      TEXT NOT NULL,
    actor     TEXT,
    subject   TEXT,
    job_id    TEXT,
    what      TEXT NOT NULL,
    why       TEXT NOT NULL,
    data      TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash      TEXT NOT NULL
);
"""


def create_tables(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = _connect(path)
    try:
        found = db.execute("PRAGMA user_version").fetchone()[0]
        is_new = db.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
        if not is_new and found != SCHEMA_VERSION:
            raise SystemExit(
                f"{path} was made by another version of this code. Rename it, then"
                " start again. Agents keep their keys, but trust and jobs start fresh."
            )
        db.execute("PRAGMA journal_mode = WAL")  # Readers do not block the writer.
        db.executescript(f"{SCHEMA} PRAGMA user_version = {SCHEMA_VERSION};")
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

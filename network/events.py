"""The activity log: what happened, and why. See CONTRACT.md, section 10."""

import json
import time


def add_event(
    db, type, what, why, *, actor=None, subject=None, job_id=None, data=None
) -> int:
    """Write one event in the caller's transaction and return its number."""
    cursor = db.execute(
        "INSERT INTO events (time_ms, type, actor, subject, job_id, what, why, data)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (time.time_ns() // 1_000_000, type, actor, subject, job_id, what, why,
         json.dumps(data or {})),
    )
    return cursor.lastrowid


def list_events(db, after: int, limit: int, job_id=None, agent_id=None) -> list[dict]:
    """Return events in order, optionally for one job or one agent."""
    rows = db.execute(
        "SELECT * FROM events WHERE seq > ?1"
        " AND (?2 IS NULL OR job_id = ?2)"
        " AND (?3 IS NULL OR actor = ?3 OR subject = ?3)"
        " ORDER BY seq LIMIT ?4",
        (after, job_id, agent_id, limit),
    )
    return [
        {**dict(row), "data": json.loads(row["data"]), "prev_hash": None, "hash": None}
        for row in rows
    ]

"""The activity log: what happened, and why."""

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

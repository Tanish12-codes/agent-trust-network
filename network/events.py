"""The activity log: what happened, and why. See CONTRACT.md, section 10.

Every event includes the hash of the one before it, so editing or removing an
old event breaks the chain from there on.
"""

import hashlib
import json
import time

FIRST_HASH = "0" * 64


def add_event(
    db, type, what, why, *, actor=None, subject=None, job_id=None, data=None
) -> int:
    """Write one event in the caller's transaction and return its number.

    The transaction already holds the write lock, so no other event can take
    the same place in the chain.
    """
    last = db.execute("SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
    event = {
        "seq": last["seq"] + 1 if last else 1,
        "time_ms": time.time_ns() // 1_000_000,
        "type": type, "actor": actor, "subject": subject, "job_id": job_id,
        "what": what, "why": why, "data": data or {},
        "prev_hash": last["hash"] if last else FIRST_HASH,
    }
    db.execute(
        "INSERT INTO events (seq, time_ms, type, actor, subject, job_id, what, why,"
        " data, prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (*({**event, "data": json.dumps(event["data"])}).values(), _hash(event)),
    )
    return event["seq"]


def list_events(db, after: int, limit: int, job_id=None, agent_id=None) -> list[dict]:
    """Return events in order, optionally for one job or one agent."""
    rows = db.execute(
        "SELECT * FROM events WHERE seq > ?1"
        " AND (?2 IS NULL OR job_id = ?2)"
        " AND (?3 IS NULL OR actor = ?3 OR subject = ?3)"
        " ORDER BY seq LIMIT ?4",
        (after, job_id, agent_id, limit),
    )
    return [_from_row(row) for row in rows]


def verify_chain(db) -> dict:
    """Recalculate every hash, and report the first event that does not fit."""
    checked, expected = 0, FIRST_HASH
    for row in db.execute("SELECT * FROM events ORDER BY seq"):
        event = _from_row(row)
        stored = event.pop("hash")
        if event["prev_hash"] != expected or stored != _hash(event):
            return {"ok": False, "checked": checked, "first_bad_seq": event["seq"]}
        checked, expected = checked + 1, stored
    return {"ok": True, "checked": checked, "first_bad_seq": None}


def _hash(event: dict) -> str:
    """SHA-256 of the event without its own hash, as JSON in one fixed form."""
    text = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _from_row(row) -> dict:
    return {**dict(row), "data": json.loads(row["data"])}

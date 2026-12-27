"""The front door for agents: prove who sent a message, then act on it.

The order of the checks is fixed by CONTRACT.md, section 3.
"""

import sqlite3
import time

from network import control, jobs, registry, results, reviews
from network.config import Settings
from network.database import reading, transaction
from network.errors import ApiError
from network.events import add_event
from shared.envelope import parse_envelope, read_message, signature_ok

NONCE_KEPT_SECONDS = 600


def handle_message(settings: Settings, raw: bytes) -> dict:
    """Return the reply, or log the refusal and raise ApiError."""
    message = None
    proven = False
    try:
        envelope, message = _read(raw)
        # The signature comes first. Otherwise a forged message could use up
        # a nonce that belongs to its victim.
        _check_sender(settings, envelope, message)
        _use_nonce(settings, message)
        proven = True
        # Only an invitation is addressed to another agent.
        if (message["recipient"] == "network") == (message["action"] == "invite"):
            raise ApiError("wrong_recipient", "This action has the wrong recipient")
        with transaction(settings.database) as db:
            return {"ok": True, **_act(db, settings, message, envelope)}
    except ApiError as error:
        _log_refusal(settings, message, proven, error)
        raise


def _read(raw: bytes) -> tuple[dict, dict]:
    try:
        envelope = parse_envelope(raw)
        return envelope, read_message(envelope)
    except ValueError as error:
        raise ApiError("malformed", f"Not a valid message: {error}") from None


def _check_sender(settings: Settings, envelope: dict, message: dict) -> None:
    """Check the signature with the sender's own key, then the time."""
    if message["action"] == "register":
        public_key = message["body"].get("public_key")
    else:
        with reading(settings.database) as db:
            agent = registry.find_agent(db, message["sender"])
        if agent is None:
            raise ApiError("unknown_sender", "This agent is not registered")
        public_key = agent["public_key"]

    if not signature_ok(envelope, public_key):
        raise ApiError("bad_signature", "The sender's key did not sign this message")
    if abs(int(time.time()) - message["timestamp"]) > settings.message_window_seconds:
        raise ApiError("stale_message", "The message time is too far from server time")


def _use_nonce(settings: Settings, message: dict) -> None:
    """Use up the nonce in its own transaction, so it stays used even if the
    action is refused. The primary key makes two equal messages collide."""
    now = int(time.time())
    try:
        with transaction(settings.database) as db:
            db.execute(
                "DELETE FROM used_nonces WHERE used_at < ?",
                (now - NONCE_KEPT_SECONDS - settings.message_window_seconds,),
            )
            db.execute(
                "INSERT INTO used_nonces (sender, nonce, used_at) VALUES (?, ?, ?)",
                (message["sender"], message["nonce"], now),
            )
    except sqlite3.IntegrityError:
        raise ApiError("replayed", "This message was already received") from None


def _act(db, settings: Settings, message: dict, envelope: dict) -> dict:
    action, sender = message["action"], message["sender"]
    if action != "poll":
        # Checked in the same transaction as the action itself, so a stop can
        # never slip in between the check and the change.
        control.require_running(db)
        agent = registry.find_agent(db, sender)
        if agent and agent["status"] == "paused":
            raise ApiError("agent_paused", "The operator has paused this agent")
    if action == "register":
        agent = registry.register(db, sender, message["body"])
        return {"agent": registry.public_view(agent, settings.online_seconds)}
    if action == "poll":
        registry.mark_seen(db, sender)
        jobs.note_halted(db, message)
        agent = registry.find_agent(db, sender)
        return {
            "agent_status": agent["status"],
            "network_status": "running" if control.find_stop_id(db) is None else "stopped",
            "trust": agent["trust"],
            "tasks": jobs.open_tasks(db, settings, sender),
        }
    if action == "accept":
        return jobs.accept(db, settings, message)
    if action == "decline":
        return jobs.decline(db, settings, message)
    if action == "invite":
        return jobs.invite(db, settings, message, envelope)
    if action == "submit":
        return results.submit(db, settings, message, envelope)
    if action == "review":
        return reviews.add_review(db, message)
    raise ApiError("malformed", "Unknown action")


def _log_refusal(settings, message, proven: bool, error: ApiError) -> None:
    """Log it. The named sender is only the actor if its own key proved it."""
    sender = message["sender"] if message else None
    late_result = proven and message["action"] == "submit"
    with transaction(settings.database) as db:
        add_event(
            db, "result_rejected" if late_result else "message_rejected",
            "The network refused a message", error.message,
            actor=sender if proven else None,
            data={"code": error.code, "claimed_sender": sender},
        )

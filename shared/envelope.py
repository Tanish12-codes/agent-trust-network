"""The signed message format. See CONTRACT.md, section 3.

An envelope is {"payload": text, "signature": text}. The payload is the message
written as JSON. The signature covers that exact text, so the receiver checks
the bytes it was sent and never has to rebuild them.
"""

import json
import re
import secrets
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from shared.identity import (
    agent_id_for,
    decode_bytes,
    encode_bytes,
    public_key_text,
    read_public_key,
)

VERSION = 1
SIGNING_PREFIX = b"agent-trust-v1\n"
AGENT_ID = re.compile(r"ag_[0-9a-f]{32}")
NONCE = re.compile(r"[0-9a-f]{32}")
FIELDS = {
    "v", "sender", "recipient", "action", "job_id", "timestamp", "nonce", "body",
}


def make_envelope(key, action, body, recipient="network", job_id=None) -> dict:
    """Build a new signed message with the current time and a fresh nonce."""
    # Escaping other alphabets would more than double the size of a Hindi message.
    return sign_text(key, json.dumps({
        "v": VERSION,
        "sender": agent_id_for(public_key_text(key)),
        "recipient": recipient,
        "action": action,
        "job_id": job_id,
        "timestamp": int(time.time()),
        "nonce": secrets.token_hex(16),
        "body": body,
    }, ensure_ascii=False))


def sign_message(key: Ed25519PrivateKey, message: dict) -> dict:
    """Write the message as JSON text and sign that text."""
    return sign_text(key, json.dumps(message))


def sign_text(key: Ed25519PrivateKey, payload: str) -> dict:
    return {
        "payload": payload,
        "signature": encode_bytes(key.sign(signed_bytes(payload))),
    }


def signed_bytes(payload: str) -> bytes:
    """The prefix stops a signature made for another program working here."""
    return SIGNING_PREFIX + payload.encode("utf-8")


def signature_ok(envelope: dict, public_key: str) -> bool:
    """True if this key signed the payload and the sender ID matches the key."""
    try:
        read_public_key(public_key).verify(
            decode_bytes(envelope["signature"]), signed_bytes(envelope["payload"])
        )
        return read_message(envelope)["sender"] == agent_id_for(public_key)
    except (InvalidSignature, ValueError, KeyError, TypeError, AttributeError):
        return False


def parse_envelope(raw: bytes) -> dict:
    """Read an envelope from a request. Raise ValueError if it is wrong."""
    envelope = _read_json(raw.decode("utf-8"))
    if (
        not isinstance(envelope, dict)
        or set(envelope) != {"payload", "signature"}
        or not all(isinstance(value, str) for value in envelope.values())
    ):
        raise ValueError("an envelope must have a payload and a signature, both text")
    return envelope


def read_message(envelope: dict) -> dict:
    """Read the message inside. This does not prove who sent it."""
    message = _read_json(envelope["payload"])
    _check_fields(message)
    return message


def _check_fields(message) -> None:
    if not isinstance(message, dict) or set(message) != FIELDS:
        raise ValueError("the message must have exactly the agreed fields")

    # type() instead of isinstance(), because True counts as an int in Python.
    rules = {
        "v": type(message["v"]) is int and message["v"] == VERSION,
        "sender": _matches(AGENT_ID, message["sender"]),
        "recipient": message["recipient"] == "network"
        or _matches(AGENT_ID, message["recipient"]),
        "action": isinstance(message["action"], str),
        "job_id": message["job_id"] is None or isinstance(message["job_id"], str),
        "timestamp": type(message["timestamp"]) is int,
        "nonce": _matches(NONCE, message["nonce"]),
        "body": isinstance(message["body"], dict),
    }
    wrong = [name for name, ok in rules.items() if not ok]
    if wrong:
        raise ValueError(f"wrong value in: {', '.join(wrong)}")


def _matches(pattern: re.Pattern, value) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _read_json(text: str):
    """Read JSON strictly: no decimals, repeated names or broken characters."""
    try:
        value = json.loads(
            text,
            parse_float=_refuse_number,
            parse_constant=_refuse_number,
            object_pairs_hook=_object_without_repeats,
        )
        json.dumps(value, ensure_ascii=False).encode("utf-8")
    except RecursionError:
        raise ValueError("the message is nested too deeply") from None
    return value


def _refuse_number(text: str):
    raise ValueError(f"{text} is not allowed, use whole numbers")


def _object_without_repeats(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("a field name is repeated")
    return result

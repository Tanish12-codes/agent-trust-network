"""Agent identity: Ed25519 keys, and IDs made from the public key."""

import base64
import hashlib
import os
import re

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from shared.paths import data_dir

KEY_BYTES = 32


def encode_bytes(raw: bytes) -> str:
    """Write bytes as base64url text without padding."""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def decode_bytes(text: str) -> bytes:
    """Read base64url text. Raise ValueError unless it is in the exact form
    encode_bytes writes, so one value never has two spellings."""
    raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    if encode_bytes(raw) != text:
        raise ValueError("not in the expected base64url form")
    return raw


def public_key_text(key: Ed25519PrivateKey) -> str:
    return encode_bytes(key.public_key().public_bytes_raw())


def read_public_key(public_key: str) -> Ed25519PublicKey:
    """Raise ValueError if the text is not a valid public key."""
    return Ed25519PublicKey.from_public_bytes(decode_bytes(public_key))


def agent_id_for(public_key: str) -> str:
    """The ID comes from the key, so copying a name gains nothing."""
    raw = decode_bytes(public_key)
    if len(raw) != KEY_BYTES:
        raise ValueError("a public key must be 32 bytes")
    return "ag_" + hashlib.sha256(raw).hexdigest()[:32]


def load_or_create_key(name: str) -> Ed25519PrivateKey:
    """Load keys/<name>.key, creating it on first use."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", name):
        raise ValueError("a key name may use only letters, digits, - and _")

    path = data_dir() / "keys" / f"{name}.key"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        # O_EXCL makes this fail if the file exists, so a key is never replaced.
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return Ed25519PrivateKey.from_private_bytes(
            decode_bytes(path.read_text("ascii").strip())
        )

    key = Ed25519PrivateKey.generate()
    with os.fdopen(handle, "w", encoding="ascii") as file:
        file.write(encode_bytes(key.private_bytes_raw()))
    return key

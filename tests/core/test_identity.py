"""Keys, IDs and the exact bytes that are signed."""

import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from shared.envelope import (
    make_envelope,
    parse_envelope,
    read_message,
    sign_message,
    signature_ok,
)
from shared.identity import agent_id_for, load_or_create_key, public_key_text

# The worked example in CONTRACT.md, section 3.
EXAMPLE_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
EXAMPLE = {
    "v": 1, "sender": "ag_56475aa75463474c0285df5dbf2bcab7", "recipient": "network",
    "action": "accept", "job_id": "job_1", "timestamp": 1798390800,
    "nonce": "00112233445566778899aabbccddeeff", "body": {"task_id": "task_1"},
}


def test_matches_the_contract_example():
    public_key = public_key_text(EXAMPLE_KEY)
    signed = sign_message(EXAMPLE_KEY, EXAMPLE)
    assert public_key == "A6EHv_POEL4dcN0Y50vAmWfk1jCbpQ1fHdyGZBJVMbg"
    assert agent_id_for(public_key) == EXAMPLE["sender"]
    assert signed["signature"] == (
        "5m_jE3EKgRIuQ6wO0OGavbW1v5BfubqfkE13dd5GcKFJCorCGXCE9EDrMvy-iorJB8"
        "Ux393CIzcVLK_0itmyAA"
    )


@pytest.mark.parametrize("field, value", [
    ("action", "decline"), ("recipient", EXAMPLE["sender"]), ("job_id", "job_2"),
    ("timestamp", 1798390801), ("nonce", "f" * 32), ("body", {"task_id": "task_2"}),
])
def test_changing_any_field_breaks_the_signature(field, value):
    signed = sign_message(EXAMPLE_KEY, EXAMPLE)
    public_key = public_key_text(EXAMPLE_KEY)
    assert signature_ok(signed, public_key)
    changed = json.dumps({**EXAMPLE, field: value})
    assert not signature_ok({**signed, "payload": changed}, public_key)


def test_the_exact_text_is_signed_not_its_meaning():
    signed = sign_message(EXAMPLE_KEY, EXAMPLE)
    respaced = json.dumps(EXAMPLE, indent=1)
    assert json.loads(respaced) == json.loads(signed["payload"])
    assert not signature_ok({**signed, "payload": respaced}, public_key_text(EXAMPLE_KEY))


def test_key_is_saved_and_loaded_again(tmp_path, monkeypatch):
    monkeypatch.setenv("ATN_DATA_DIR", str(tmp_path))
    first = public_key_text(load_or_create_key("writer-1"))
    assert public_key_text(load_or_create_key("writer-1")) == first
    assert public_key_text(load_or_create_key("writer-2")) != first


def test_key_name_cannot_leave_the_keys_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("ATN_DATA_DIR", str(tmp_path))
    with pytest.raises(ValueError):
        load_or_create_key("../outside")


def as_bytes(**changes):
    message = read_message(make_envelope(EXAMPLE_KEY, "poll", {}))
    return json.dumps(sign_message(EXAMPLE_KEY, {**message, **changes})).encode()


@pytest.mark.parametrize("raw", [
    b"not json", b"[]", b"{}", b"\xff", b"[" * 60_000,
    b'{"payload": "{}", "payload": "{}", "signature": ""}',
    b'{"payload": {}, "signature": ""}', b'{"payload": "\\ud800", "signature": ""}',
    as_bytes(extra=1), as_bytes(v=True), as_bytes(timestamp="now"),
    as_bytes(body=[]), as_bytes(body={"score": 1.5}), as_bytes(nonce="short"),
    as_bytes(body={"text": "\ud800"}),
])
def test_badly_formed_messages_are_refused(raw):
    with pytest.raises(ValueError):
        read_message(parse_envelope(raw))

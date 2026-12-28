"""Impersonation, signatures and replay, tested on the real server code."""

import json
import re
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from attacks.common import (
    AttackError,
    Identity,
    change_and_sign,
    change_only,
    read_agent,
    send,
)
from attacks.impersonation import PROTECTED, attack
from network.app import create_app
from network.config import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(tmp_path, "test-operator-key")


@pytest.fixture
def http(settings):
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def victim(http):
    agent = Identity("Victim", "victim-owner")
    assert send(http, agent.register_message()).ok
    return agent


def test_earned_trust_is_safe_on_a_live_network(live_network):
    report = attack(live_network, "test-operator-key", pause=0.02)
    assert report.blocked
    assert report.reputation[0].count("write_quiz 55 (0 failures)") == 2
    assert "earned 5 of its trust from a real job" in str(report)


def test_whole_attack_is_blocked(http):
    report = attack(http, "test-operator-key")
    assert len(report.attempts) == 6
    # The victim has trust to steal, and still has it afterwards.
    assert report.reputation[0].count("write_quiz 50 (0 failures)") == 2
    assert report.reputation[1].count("write_quiz 0 (0 failures)") == 2
    assert [a.tried for a in report.attempts if a.got_through] == []
    assert report.harm == []
    assert "RESULT: BLOCKED" in str(report)


@pytest.mark.parametrize(
    "change",
    [
        {"action": "accept"},
        {"body": {"task_id": "task_1"}},
        {"job_id": "job_1"},
        {"recipient": "ag_" + "0" * 32},
        {"nonce": "0" * 32},
        {"timestamp": int(time.time()) + 5},
    ],
    ids=lambda change: next(iter(change)),
)
def test_changing_any_signed_field_breaks_the_signature(http, victim, change):
    envelope = change_only(victim.message("poll", {}), **change)
    assert send(http, envelope).code == "bad_signature"


def test_even_an_extra_space_breaks_the_signature(http, victim):
    envelope = victim.message("poll", {})
    changed = {**envelope, "payload": envelope["payload"] + " "}
    assert send(http, changed).code == "bad_signature"
    assert send(http, envelope).ok


def test_forged_messages_leave_the_victim_unchanged(http, victim):
    before = read_agent(http, victim.agent_id)
    forger = Identity("Forger", "forger-owner")
    for _ in range(5):
        real = forger.message("poll", {})
        fake = change_and_sign(real, forger.key, sender=victim.agent_id)
        assert send(http, fake).code == "bad_signature"
    after = read_agent(http, victim.agent_id)
    assert {name: after[name] for name in PROTECTED} == {
        name: before[name] for name in PROTECTED
    }


def test_forged_message_does_not_use_up_the_victims_nonce(http, victim):
    real = victim.message("poll", {})
    assert send(http, {**real, "signature": ""}).code == "bad_signature"
    assert send(http, real).ok


def test_replay_is_refused_even_after_a_restart(settings, http, victim):
    message = victim.message("poll", {})
    assert send(http, message).ok
    assert send(http, message).code == "replayed"
    with TestClient(create_app(settings)) as restarted:
        assert send(restarted, message).code == "replayed"


@pytest.mark.parametrize("seconds", [-120, 120])
def test_message_with_a_wrong_time_is_refused(http, victim, seconds):
    wrong_time = int(time.time()) + seconds
    envelope = change_and_sign(
        victim.message("poll", {}), victim.key, timestamp=wrong_time
    )
    assert send(http, envelope).code == "stale_message"


def test_unregistered_agent_is_refused(http):
    stranger = Identity("Stranger", "nobody")
    assert send(http, stranger.message("poll", {})).code == "unknown_sender"


# The attack itself must be able to fail, or BLOCKED would mean nothing.

class UnsafeServer:
    """A network with no defences: it believes every message."""

    def __init__(self, refuse_with=None):
        self.agents = {}
        self.refuse_with = refuse_with

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/agents":
            return httpx.Response(200, json={"agents": []})
        if request.url.path.endswith("/approve"):
            agent = self.agents[request.url.path.split("/")[-2]]
            agent["trust"] = {"write_quiz": 50}
            return httpx.Response(200, json=agent)
        if request.method == "GET":
            return httpx.Response(200, json=self.agents[request.url.path.split("/")[-1]])
        envelope = json.loads(request.content)
        message = json.loads(envelope["payload"])
        sender, body = message["sender"], message["body"]
        is_new = message["action"] == "register" and sender not in self.agents
        if self.refuse_with and not is_new and envelope["signature"] == "":
            error = {"code": self.refuse_with, "message": "refused"}
            return httpx.Response(400, json={"error": error})
        if message["action"] == "register":
            self.agents[sender] = {
                **body, "agent_id": sender,
                "trust": {"write_quiz": 0}, "failures": {"write_quiz": 0},
            }
        return httpx.Response(200, json={"ok": True, "agent": self.agents[sender]})


def client_for(server):
    return httpx.Client(base_url="http://test", transport=httpx.MockTransport(server))


def test_attack_reports_an_unsafe_network():
    with client_for(UnsafeServer()) as http:
        report = attack(http, "test-operator-key")
    # A copied name is harmless here, but all five forgeries must be reported.
    assert [a.got_through for a in report.attempts] == [False] + [True] * 5
    assert any("public_key" in line for line in report.harm)
    assert "RESULT: GOT THROUGH" in str(report)


def test_refusal_for_the_wrong_reason_gives_no_result():
    with client_for(UnsafeServer(refuse_with="malformed")) as http:
        with pytest.raises(AttackError, match=re.escape("expected bad_signature")):
            attack(http, "test-operator-key")

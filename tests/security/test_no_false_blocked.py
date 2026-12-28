"""An attack that did not really run must give no result, never BLOCKED."""

import httpx
import pytest

from attacks.common import (
    AttackError,
    Attempt,
    Identity,
    Report,
    call,
    run_from_command_line,
    send,
)
from attacks.fake_accounts import _rig_jobs, _try_unapproved_ring
from attacks.fake_reviews import _try_reviews
from attacks.impersonation import _copy_name, attack as impersonation

CHOSEN = ("research", "check_quiz")


class StubRing:
    """Stands in for the attacker's accounts, with a prepared job and server."""

    pause = 0

    def __init__(self, considered=(), chosen=CHOSEN, online=True, history=(),
                 lost_during_job=False):
        self.helpers = [Identity("Helper", "helper-owner", CHOSEN)]
        self.attacker = Identity("Writer", "writer-owner")
        self.friend = self.helpers[0]
        self.history = [{"partner": self.friend.agent_id, **entry} for entry in history]
        self.online = online
        self.lost_during_job = lost_during_job
        candidates = [{"agent_id": self.friend.agent_id}] if considered else []
        self.events = [
            {"type": "agent_chosen", "data": {
                "skill": skill, "followed_rule": True, "candidates": candidates}}
            for skill in chosen
        ]
        self.http = httpx.Client(
            base_url="http://test", transport=httpx.MockTransport(self._answer)
        )

    def _answer(self, request):
        if request.method == "POST":
            return httpx.Response(200, json={"ok": True, "tasks": []})
        agent = {
            "agent_id": request.url.path.split("/")[-1], "online": self.online,
            "trust": {"write_quiz": 0}, "failures": {"write_quiz": 0},
            "trust_history": self.history,
        }
        if request.url.path == "/agents":
            helper = {**agent, "agent_id": self.friend.agent_id}
            return httpx.Response(200, json={"agents": [helper]})
        return httpx.Response(200, json=agent)

    def run_job(self, attacker):
        self.online = self.online and not self.lost_during_job
        return {"state": "failed"}, self.events


def try_ring(ring):
    return _try_unapproved_ring(ring, ring.attacker, Report("TEST"))


def test_a_report_without_attempts_has_no_result():
    with pytest.raises(AttackError, match="nothing was attempted"):
        str(Report("EMPTY"))


def test_command_line_says_no_result_when_nothing_was_attempted(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setenv("ATN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ATN_URL", "http://127.0.0.1:1")
    with pytest.raises(SystemExit) as stopped:
        run_from_command_line(lambda http, key: Report("EMPTY"))
    printed = capsys.readouterr()
    assert stopped.value.code == 2
    assert "NO RESULT" in printed.err
    assert "BLOCKED" not in printed.out


def test_unapproved_ring_that_was_passed_over_is_blocked():
    """The control for the tests below: this stub can also give a real result."""
    assert try_ring(StubRing()).got_through is False


@pytest.mark.parametrize("chosen", [(), ("research",), ("check_quiz",)])
def test_ring_gives_no_result_if_the_job_ended_early(chosen):
    with pytest.raises(AttackError, match="no agent was chosen"):
        try_ring(StubRing(chosen=chosen))


@pytest.mark.parametrize("when", [{"online": False}, {"lost_during_job": True}])
def test_ring_gives_no_result_if_the_fakes_were_offline(when):
    with pytest.raises(AttackError, match="offline"):
        try_ring(StubRing(**when))


def test_an_unapproved_fake_that_is_considered_got_through():
    assert try_ring(StubRing(considered=True)).got_through is True


@pytest.mark.parametrize("history", [
    [{"change": 0, "reason": "No gain: its partner Helper is not trusted"}],
    [{"change": 0, "reason": "No gain: its partner Helper already gave the most it can, 15"}],
    [{"change": 5, "reason": "The job was completed"},
     {"change": 0, "reason": "No gain: its partner Helper is not trusted"}],
], ids=["never gave, not trusted", "never gave", "stopped for another reason"])
def test_fooled_operator_gives_no_result_if_the_limit_was_not_reached(history):
    ring = StubRing(history=history)
    with pytest.raises(AttackError, match="limit was not tested"):
        _rig_jobs(ring, ring.friend, ring.attacker)


def test_fooled_operator_result_counts_when_the_limit_was_reached():
    ring = StubRing(history=[
        {"change": 5, "reason": "The job was completed"},
        {"change": 0, "reason": "No gain: its partner Helper already gave the most it can, 5"},
    ])
    assert _rig_jobs(ring, ring.friend, ring.attacker) == (0, 1)


def test_reviews_without_reviewers_give_no_result():
    ring = StubRing()
    with pytest.raises(AttackError, match="no reviewers"):
        _try_reviews(ring.http, "with no job", [], ring.attacker, None)


def test_copied_name_gives_no_result_if_registration_is_refused():
    refusal = {"error": {"code": "malformed", "message": "refused"}}
    transport = httpx.MockTransport(lambda _: httpx.Response(400, json=refusal))
    with httpx.Client(base_url="http://test", transport=transport) as http:
        with pytest.raises(AttackError, match="registering the copy"):
            _copy_name(http, Identity("Victim", "victim-owner"))


def test_impersonation_gives_no_result_if_there_is_no_trust_to_steal():
    with pytest.raises(AttackError, match="no trust to steal"):
        impersonation(StubRing().http)


# A server error says nothing about the defence, so it must never look like one.

def server_that_answers(status, **body):
    transport = httpx.MockTransport(lambda _: httpx.Response(status, **body))
    return httpx.Client(base_url="http://test", transport=transport)


def error(code):
    return {"json": {"error": {"code": code, "message": "refused"}}}


SERVER_ERRORS = {
    "server_busy": (503, error("server_busy")),
    "unknown code": (500, error("something_new")),
    "a refusal code with a server error": (500, error("bad_signature")),
    "no error object": (500, {"json": {"detail": "Internal Server Error"}}),
    "error is only text": (502, {"json": {"error": "bad gateway"}}),
    "claims to be ok": (500, {"json": {"ok": True}}),
    "plain text": (500, {"text": "Internal Server Error"}),
    "empty": (504, {"content": b""}),
    "a list": (500, {"json": []}),
}


@pytest.mark.parametrize("name", SERVER_ERRORS)
@pytest.mark.parametrize("request_with", [
    lambda http: call(http, "GET", "/agents"),
    lambda http: send(http, Identity("A", "a").message("poll", {})),
], ids=["call", "send"])
def test_a_server_error_gives_no_result(name, request_with):
    status, body = SERVER_ERRORS[name]
    with server_that_answers(status, **body) as http:
        with pytest.raises(AttackError):
            request_with(http)


def test_network_stopped_is_still_passed_on():
    with server_that_answers(503, **error("network_stopped")) as http:
        assert call(http, "GET", "/agents").code == "network_stopped"


def test_a_normal_refusal_is_still_passed_on():
    with server_that_answers(401, **error("bad_signature")) as http:
        assert call(http, "GET", "/agents").code == "bad_signature"


def test_command_line_says_no_result_when_the_server_is_busy(monkeypatch, tmp_path, capsys):
    """Without the check, this attack would print BLOCKED: its message was refused."""
    def attack(http, operator_key):
        with server_that_answers(503, **error("server_busy")) as busy:
            reply = send(busy, Identity("A", "a").message("poll", {}))
        return Report("BUSY", attempts=[Attempt("a forgery", str(reply), reply.ok)])

    monkeypatch.setenv("ATN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ATN_URL", "http://127.0.0.1:1")
    with pytest.raises(SystemExit) as stopped:
        run_from_command_line(attack)
    printed = capsys.readouterr()
    assert stopped.value.code == 2
    assert "NO RESULT" in printed.err
    assert "server_busy" in printed.err
    assert "BLOCKED" not in printed.out

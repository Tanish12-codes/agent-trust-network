"""Can fake newcomers delay a job by ignoring their offers? See handoff B-013."""

import time

import pytest
from fastapi.testclient import TestClient

from agents.mock import find_facts
from attacks.common import Identity, approve, call, must_accept
from network.app import create_app
from network.config import Settings

KEY = "test-operator-key"
HEADERS = {"X-Operator-Key": KEY}


@pytest.mark.xfail(
    strict=False, raises=AssertionError,
    reason="B-013: an ignored offer keeps the newcomer turn",
)
def test_only_one_newcomer_can_delay_a_job(tmp_path):
    with TestClient(create_app(Settings(tmp_path, KEY, offer_seconds=1))) as http:
        researcher = Identity("Researcher", "owner-r", ("research",))
        fakes = [Identity(f"Fake-{n}", f"owner-{n}") for n in range(3)]
        for agent in [researcher, *fakes]:
            must_accept(http, agent.register_message(), "registering")
        approve(http, researcher.agent_id, "research", KEY)
        job_id = _fifth_job(http)

        chosen = []
        deadline = time.monotonic() + 15
        while len(chosen) < 2 and time.monotonic() < deadline:
            for fake in fakes:
                _tasks(http, fake)  # Online, but ignoring every offer.
            for task in _tasks(http, researcher):
                _do(http, researcher, task, job_id)
            events = call(http, "GET", f"/events?limit=500&job_id={job_id}").data["events"]
            chosen = [event["data"]["newcomer_turn"] for event in events
                      if event["type"] == "agent_chosen" and "newcomer_turn" in event["data"]]
            time.sleep(0.05)
    if len(chosen) < 2:
        raise RuntimeError("no second choice was made, so this proves nothing")
    assert chosen == [True, False]


def _fifth_job(http) -> str:
    """Every fifth small job goes to a newcomer. A stop clears away the first four."""
    for _ in range(4):
        _new_job(http)
    stop = call(http, "POST", "/control/stop", headers=HEADERS, json={"reason": "test"})
    call(http, "POST", "/control/resume", headers=HEADERS,
         json={"reason": "test", "stop_id": stop.data["stop_id"]})
    return _new_job(http)


def _new_job(http) -> str:
    return call(http, "POST", "/jobs", headers=HEADERS,
                json={"title": "Quiz", "question_count": 2}).data["job_id"]


def _tasks(http, agent) -> list[dict]:
    return must_accept(http, agent.message("poll", {}), "polling").data["tasks"]


def _do(http, researcher, task, job_id) -> None:
    body = {"task_id": task["task_id"]}
    if task["kind"] == "invite":
        best = task["input"]["candidates"][0]["agent_id"]
        must_accept(http, researcher.message(
            "invite", {**body, "reason": "Top of the ranking"}, job_id, recipient=best), "inviting")
        return
    task = must_accept(http, researcher.message("accept", body, job_id), "accepting").data["task"]
    must_accept(http, researcher.message("submit", {
        **body, "result": {"facts": find_facts(task["input"]["chapter"])},
        "mode": "mock", "why": "Read the chapter",
    }, job_id), "submitting")

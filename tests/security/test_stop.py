"""Stopping and pausing in the middle of real work, over real HTTP.

A hostile Writer ignores the stop and hands in its work anyway.
"""

import time

import pytest

from agents.mock import find_facts, write_quiz
from attacks.common import Identity, approve, call, must_accept, read_agent, send
from attacks.work import run_job
from network.jobs import SAMPLE_CHAPTER
from waiting import wait_for

KEY = "test-operator-key"
OPERATOR = {"X-Operator-Key": KEY}
CHAPTER = SAMPLE_CHAPTER.read_text("utf-8")
GOOD_QUIZ = write_quiz(CHAPTER, find_facts(CHAPTER), 2)


def operate(http, path, **body):
    reply = call(http, "POST", path, headers=OPERATOR, json={"reason": "Test", **body})
    assert reply.status in (200, 201), reply
    return reply.data


def new_job(http):
    reply = call(http, "POST", "/jobs", headers=OPERATOR,
                 json={"title": "Stop test", "question_count": 2})
    return reply.data["job_id"]


def job(http, job_id):
    return call(http, "GET", f"/jobs/{job_id}").data


def events(http):
    return call(http, "GET", "/events?limit=500").data["events"]


class StubbornWriter(Identity):
    """Accepts a task and never looks at whether it was taken away."""

    def __init__(self, http):
        super().__init__("Stubborn-Writer", "stubborn-owner")
        self.http = http
        must_accept(http, self.register_message(), "registering")
        approve(http, self.agent_id, "write_quiz", KEY)
        send(http, self.message("poll", {}))
        self.job_id = new_job(http)
        wait_for(self._offered)
        body = {"task_id": self.task["task_id"]}
        must_accept(http, self.message("accept", body, self.job_id), "accepting")

    def _offered(self):
        tasks = send(self.http, self.message("poll", {})).data["tasks"]
        self.task = tasks[0] if tasks else None
        return self.task

    def hand_in(self):
        return send(self.http, self.message("submit", {
            "task_id": self.task["task_id"], "result": GOOD_QUIZ,
            "mode": "mock", "why": "I finished it anyway",
        }, self.job_id))


def test_late_result_is_refused_during_and_after_a_stop(live_network):
    writer = StubbornWriter(live_network)
    before = read_agent(live_network, writer.agent_id)["trust"]
    stop = operate(live_network, "/control/stop")
    assert stop["jobs_stopped"] == 1
    assert writer.hand_in().code == "network_stopped"

    operate(live_network, "/control/resume", stop_id=stop["stop_id"])
    assert writer.hand_in().code == "task_closed"

    stopped = job(live_network, writer.job_id)
    assert (stopped["state"], stopped["quiz"]) == ("stopped", None)
    assert read_agent(live_network, writer.agent_id)["trust"] == before
    late = [e for e in events(live_network) if e["type"] == "result_rejected"]
    assert len(late) == 2


def test_a_paused_writer_is_replaced_and_its_late_result_is_refused(live_network):
    writer = StubbornWriter(live_network)
    before = read_agent(live_network, writer.agent_id)["trust"]
    operate(live_network, f"/agents/{writer.agent_id}/pause")
    assert writer.hand_in().code == "agent_paused"

    wait_for(lambda: job(live_network, writer.job_id)["state"] == "completed")
    assert job(live_network, writer.job_id)["writer"] != writer.agent_id
    assert read_agent(live_network, writer.agent_id)["trust"] == before


@pytest.mark.parametrize("live_network", [2], indirect=True)
@pytest.mark.parametrize("state", ["researching", "writing"])
def test_honest_agents_halt_in_the_middle_of_work(live_network, state):
    """Each piece of work takes 2 seconds, so a stop always lands inside it."""
    http = live_network
    job_id = new_job(http)
    wait_for(lambda: job(http, job_id)["state"] == state, seconds=20)
    wait_for(lambda: any(
        e["type"] == "task_accepted" and e["job_id"] == job_id
        and (state == "researching" or "write task" in e["what"]) for e in events(http)))
    time.sleep(0.5)  # An agent starts work at the poll after it accepted a task.
    stopped = operate(http, "/control/stop")
    wait_for(lambda: any(e["type"] == "work_halted" for e in events(http)))
    time.sleep(0.5)  # Time for any forbidden change to show up.

    after = [e for e in events(http) if e["seq"] >= stopped["stop_id"]]
    halted = next(e for e in after if e["type"] == "work_halted")
    # The agents poll every 0.05 s here, so 2 seconds is generous.
    assert halted["time_ms"] - after[0]["time_ms"] < 2000
    forbidden = {"result_accepted", "trust_changed", "job_completed"}
    assert [e["type"] for e in after if e["type"] in forbidden] == []
    assert job(http, job_id)["state"] == "stopped"


def test_one_partner_stops_giving_trust_after_15_points(live_network):
    writer = Identity("Busy-Writer", "busy-owner")
    must_accept(live_network, writer.register_message(), "registering")
    approve(live_network, writer.agent_id, "write_quiz", KEY)
    for _ in range(6):
        run_job(live_network, writer, write_quiz, KEY, pause=0.02)
    page = read_agent(live_network, writer.agent_id)
    assert page["trust"] == {"write_quiz": 65}
    assert any("already gave" in entry["reason"] for entry in page["trust_history"])

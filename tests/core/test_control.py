"""Pausing one agent, stopping everything, and refusing late results."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient
from team import GOOD_QUIZ, PASS, Team, code

from agents.client import NetworkClient
from agents.runner import AgentRunner
from network.app import create_app

OPERATOR = {"X-Operator-Key": "test-operator-key"}
CHANGES = {"result_accepted", "trust_changed", "job_completed"}


@pytest.fixture
def team(http, join, new_job):
    return Team(http, join, new_job)


@pytest.fixture
def operate(http):
    def send(path, server=http, **body):
        return server.post(path, headers=OPERATOR, json={"reason": "Test", **body})
    return send


def ready_to_check(team):
    """Bring the job to where the Checker is about to submit."""
    team.write(GOOD_QUIZ)
    [task] = team.checker.tasks()
    team.checker.answer("accept", task)
    return task


def test_stop_ends_jobs_and_refuses_late_results(http, team, operate):
    task = ready_to_check(team)
    reply = operate("/control/stop").json()
    assert reply["jobs_stopped"] == 1
    assert code(team.submit(team.checker, task, PASS)) == "network_stopped"
    assert (team.job()["state"], team.job()["quiz"]) == ("stopped", None)
    assert team.trust(team.checker) == 50
    after = http.get("/events", params={"after": reply["stop_id"]}).json()["events"]
    assert not CHANGES & {event["type"] for event in after}
    assert "result_rejected" in {event["type"] for event in after}


def test_a_stopped_job_stays_stopped_after_resuming(team, operate, new_job):
    task = ready_to_check(team)
    stop_id = operate("/control/stop").json()["stop_id"]
    assert code(new_job()) == "network_stopped"
    assert operate("/control/resume", stop_id=stop_id).json() == {"network_status": "running"}
    assert code(team.submit(team.checker, task, PASS)) == "task_closed"
    assert team.job()["state"] == "stopped"
    assert new_job().status_code == 201


def test_stop_and_pause_survive_a_restart(settings, http, team, operate):
    [writer, _] = team.writers.values()
    operate(f"/agents/{writer.agent_id}/pause")
    stop_id = operate("/control/stop").json()["stop_id"]
    with TestClient(create_app(settings)) as restarted:
        assert restarted.get("/status").json()["stop_id"] == stop_id
        assert restarted.get(f"/agents/{writer.agent_id}").json()["status"] == "paused"


def test_an_old_resume_cannot_undo_a_newer_stop(operate, http):
    first = operate("/control/stop").json()["stop_id"]
    assert operate("/control/stop").json()["stop_id"] == first  # Safe to repeat.
    operate("/control/resume", stop_id=first)
    second = operate("/control/stop").json()["stop_id"]
    assert code(operate("/control/resume", stop_id=first)) == "stale_resume"
    assert http.get("/status").json()["stop_id"] == second


def test_a_paused_agent_is_replaced_and_loses_no_trust(team, operate):
    [task] = team.researcher.tasks()
    first, second = team.writers.values()
    team.researcher.answer("invite", task, recipient=first.agent_id, reason="Ok")
    [offer] = first.tasks()
    first.answer("accept", offer)
    paused = operate(f"/agents/{first.agent_id}/pause").json()
    assert paused["status"] == "paused"
    assert code(team.submit(first, offer, GOOD_QUIZ)) == "agent_paused"
    assert first.tasks() == []
    [task] = team.researcher.tasks()
    assert [a["agent_id"] for a in task["input"]["candidates"]] == [second.agent_id]
    assert (team.trust(first), team.job()["writer_attempts"]) == (0, 0)


def test_registering_again_does_not_end_a_pause(http, writer, operate):
    page = f"/agents/{writer.agent_id}"
    pause_id = operate(f"{page}/pause").json()["pause_id"]
    assert code(writer.register()) == "agent_paused"
    assert http.get(page).json()["status"] == "paused"
    assert code(operate(f"{page}/resume", pause_id=pause_id + 1)) == "stale_resume"
    assert operate(f"{page}/resume", pause_id=pause_id).json()["status"] == "active"


def test_a_paused_researcher_is_replaced(http, join, team, operate):
    backup = join("Researcher-2", "research")
    operate(f"/agents/{team.researcher.agent_id}/pause")
    assert team.job()["state"] == "researching"
    assert [task["kind"] for task in backup.tasks()] == ["research"]


def test_a_stop_and_a_result_together_never_half_finish(http, join, new_job, operate):
    """Send both at the same moment, many times. Either may win, but never both."""
    team = Team(http, join, new_job, writers=1)
    outcomes = set()
    for round_number in range(8):
        if round_number:
            team.start(new_job)
        task = ready_to_check(team)
        with ThreadPoolExecutor(2) as pool:
            result = pool.submit(team.submit, team.checker, task, PASS)
            stopped = pool.submit(operate, "/control/stop").result().json()
        finished = result.result().status_code == 200
        job = team.job()
        assert job["state"] == ("completed" if finished else "stopped")
        assert (job["quiz"] is not None) == finished
        after = http.get("/events", params={"after": stopped["stop_id"], "limit": 500})
        assert not CHANGES & {event["type"] for event in after.json()["events"]}
        outcomes.add(job["state"])
        operate("/control/resume", stop_id=stopped["stop_id"])
    assert outcomes <= {"completed", "stopped"}


def test_control_needs_the_operator_key(http, writer):
    for path in ("/control/stop", "/control/resume", f"/agents/{writer.agent_id}/pause",
                 f"/agents/{writer.agent_id}/resume"):
        reply = http.post(path, json={"reason": "x", "stop_id": 1, "pause_id": 1})
        assert code(reply) == "bad_operator_key"


@pytest.mark.parametrize("body", [
    {"halted": "task_1"}, {"halted": [1]}, {"halted": ["x"] * 51}, {"extra": 1},
])
def test_badly_formed_polls_are_refused(writer, body):
    assert code(writer.send("poll", body)) == "malformed"


def test_an_agent_cancels_running_work_and_says_so(settings, http, join, new_job, operate):
    """Uses the real agent loop, with work that would take a minute."""
    researcher = join("Researcher-1", "research")
    new_job()

    async def stop_midway():
        transport = httpx.ASGITransport(app=create_app(settings))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as link:
            runner = AgentRunner(NetworkClient(researcher.key, link), researcher.profile,
                                 poll_seconds=0.02, think_seconds=60)
            loop = asyncio.create_task(runner.run())
            await until(link, "task_accepted")
            await asyncio.sleep(0.1)  # Let the work begin.
            await link.post("/control/stop", headers=OPERATOR, json={"reason": "Test"})
            events = await until(link, "work_halted")
            loop.cancel()
            return events

    async def until(link, kind):
        for _ in range(300):
            events = (await link.get("/events")).json()["events"]
            if kind in [event["type"] for event in events]:
                return events
            await asyncio.sleep(0.02)
        raise AssertionError(f"no {kind} event")

    halted = [e for e in asyncio.run(stop_midway()) if e["type"] == "work_halted"]
    assert [event["actor"] for event in halted] == [researcher.agent_id]

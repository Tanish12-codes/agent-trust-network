"""An agent survives a server error, and a lost result is handed in again."""

import asyncio
import json
import sqlite3

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from agents import runner as runner_module
from agents.client import NetworkClient, Refused
from agents.runner import AgentRunner
from conftest import OPERATOR
from network import database, jobs
from network.app import create_app
from shared.envelope import read_message

BUSY = (503, {"json": {"error": {"code": "server_busy", "message": "Try again"}}})
SERVER_PROBLEMS = {
    "a 500": (500, {"text": "Internal Server Error"}),
    "a 5xx in another form": (502, {"json": {"detail": "Bad gateway"}}),
    "an unreadable 200": (200, {"text": "<html>"}),
    "a 200 that is a list": (200, {"json": []}),
    "server_busy": BUSY,
}


class BrokenLink(httpx.AsyncBaseTransport):
    """Passes messages to the real server, but spoils the first reply to one
    action. The server may or may not have done the work before that."""

    def __init__(self, app, action=None, problem=None, server_did_it=False):
        self._real = httpx.ASGITransport(app=app)
        self._action, self._problem = action, problem
        self._server_did_it = server_did_it
        self.sent = []

    async def handle_async_request(self, request):
        action = "look up"
        if request.method == "POST":
            action = read_message(json.loads(request.content))["action"]
        self.sent.append(action)
        if action != self._action or self.sent.count(action) > 1:
            return await self._real.handle_async_request(request)
        if self._server_did_it:
            await self._real.handle_async_request(request)
        status, body = self._problem
        return httpx.Response(status, **body)


@pytest.fixture
def run_researcher(settings, monkeypatch):
    """Run a real agent until ready() is true. Fail if the agent ends first."""
    monkeypatch.setattr(runner_module, "RETRY_SECONDS", 0.02)
    key = Ed25519PrivateKey.generate()

    def run(link, ready):
        async def drive():
            async with httpx.AsyncClient(transport=link, base_url="http://test") as http:
                client = NetworkClient(key, http)
                loop = asyncio.create_task(AgentRunner(client, {
                    "public_key": client.public_key, "name": "Researcher-1",
                    "owner": "owner-a", "skills": ["research"],
                    "permissions": ["read_chapter", "submit_work", "invite_agents"],
                }, poll_seconds=0.02).run())
                try:
                    async with asyncio.timeout(5):
                        while not await asyncio.to_thread(ready, client.agent_id):
                            if loop.done():
                                loop.result()
                            await asyncio.sleep(0.01)
                finally:
                    loop.cancel()
                    await asyncio.gather(loop, return_exceptions=True)
                return client.agent_id
        return asyncio.run(drive())
    return run


@pytest.mark.parametrize("name", SERVER_PROBLEMS)
@pytest.mark.parametrize("action", ["register", "poll"])
def test_an_agent_goes_on_after_a_server_problem(settings, run_researcher, capsys, action, name):
    link = BrokenLink(create_app(settings), action, SERVER_PROBLEMS[name])
    run_researcher(link, lambda _: link.sent.count("poll") >= 3)
    assert "trying again" in capsys.readouterr().out


@pytest.mark.parametrize("server_did_it", [False, True])
@pytest.mark.parametrize("name", SERVER_PROBLEMS)
def test_a_result_is_handed_in_again_and_no_trust_is_lost(
        settings, http, join, new_job, run_researcher, name, server_did_it):
    join("Checker-1", "check_quiz")
    join("Writer-1")
    link = BrokenLink(create_app(settings), "submit", SERVER_PROBLEMS[name], server_did_it)
    job_ids, polls_then = [], []

    def result_types():
        events = http.get("/events", params={"job_id": job_ids[0]}).json()["events"]
        return [event["type"] for event in events]

    def facts_arrived(agent_id):
        if link.sent.count("poll") and not job_ids:
            http.post(f"/agents/{agent_id}/approve", headers=OPERATOR,
                      json={"skill": "research", "reason": "First trusted agent"})
            job_ids.append(new_job().json()["job_id"])
        if not job_ids or not result_types().count("result_accepted"):
            return False
        polls_then.append(link.sent.count("poll"))
        return link.sent.count("poll") >= polls_then[0] + 5  # Time for a wrong repeat.

    agent_id = run_researcher(link, facts_arrived)
    assert result_types().count("result_accepted") == 1
    assert "result_rejected" not in result_types()
    assert http.get(f"/agents/{agent_id}").json()["trust"]["research"] == 50


def test_work_dropped_while_looking_someone_up_starts_again():
    """A lost lookup must not leave a task that is never tried again."""
    async def lose_once():
        agent = AgentRunner(None, {"name": "Writer-1"})
        async def lost(_):
            raise httpx.ConnectError("gone")
        agent._write = lost
        task = {"task_id": "t1", "kind": "write", "state": "accepted"}
        await agent._handle(task)
        await agent._running["t1"]
        return agent._running
    assert asyncio.run(lose_once()) == {}


def test_a_stop_is_a_refusal_and_not_a_lost_connection():
    body = {"error": {"code": "network_stopped", "message": "Stopped"}}
    with pytest.raises(Refused) as refusal:
        NetworkClient._read(httpx.Response(503, json=body))
    assert refusal.value.code == "network_stopped"


def test_a_normal_stop_and_resume_still_works(settings, http, run_researcher, capsys):
    stop_id = http.post("/control/stop", headers=OPERATOR, json={"reason": "Test"}).json()["stop_id"]
    link = BrokenLink(create_app(settings))

    def resumed_and_polled(_):
        if link.sent.count("register") == 2:
            http.post("/control/resume", headers=OPERATOR,
                      json={"stop_id": stop_id, "reason": "Go on"})
        return link.sent.count("poll") >= 2

    run_researcher(link, resumed_and_polled)
    said = capsys.readouterr().out
    assert "is waiting, because the network is stopped" in said
    assert "trying again" not in said


# The server's side.

def test_a_locked_database_is_reported_as_busy(settings, writer, monkeypatch):
    real_connect = sqlite3.connect
    monkeypatch.setattr(database.sqlite3, "connect",
                        lambda path, timeout, **options: real_connect(path, timeout=0.05, **options))
    lock = real_connect(settings.database, isolation_level=None)
    lock.execute("BEGIN IMMEDIATE")
    try:
        reply = writer.send("poll")
    finally:
        lock.close()
    assert reply.status_code == 503
    assert reply.json()["error"]["code"] == "server_busy"
    assert writer.send("poll").status_code == 200


def test_any_other_database_error_is_still_a_500(settings, monkeypatch):
    def broken(_):
        raise sqlite3.OperationalError("no such table: jobs")
    monkeypatch.setattr(jobs, "list_jobs", broken)
    with TestClient(create_app(settings), raise_server_exceptions=False) as http:
        assert http.get("/jobs").status_code == 500

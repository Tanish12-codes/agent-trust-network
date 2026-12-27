"""A real server and four real agents, each talking over HTTP on localhost."""

import asyncio
import threading

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from agents.__main__ import ROLES
from agents.client import NetworkClient
from agents.runner import AgentRunner
from attacks.common import Identity, approve
from network.app import create_app
from network.config import Settings
from waiting import wait_for

OPERATOR_KEY = "test-operator-key"
TEAM = [("researcher", "Researcher-1"), ("writer", "Writer-1"),
        ("writer", "Writer-2"), ("checker", "Checker-1")]


@pytest.fixture
def work_started():
    """The kinds of task the agents have really begun, in order."""
    return []


@pytest.fixture
def live_network(tmp_path, request, work_started):
    """Yield an HTTP client for a running network with four honest agents.

    A test can set how long each piece of work takes, to stop it in the middle.
    """
    think_seconds = getattr(request, "param", 0)
    # Port 0 lets Windows pick a free port, so tests never hit a real network.
    server = uvicorn.Server(uvicorn.Config(
        create_app(Settings(tmp_path, OPERATOR_KEY)), port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_for(lambda: server.started)
    url = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"

    stop = threading.Event()
    team = [(role, Identity(name, f"owner of {name}")) for role, name in TEAM]
    agents = threading.Thread(target=lambda:
        asyncio.run(_run_team(url, team, stop, think_seconds, work_started)))
    with httpx.Client(base_url=url, timeout=10, trust_env=False) as http:
        agents.start()
        try:
            for role, agent in team:
                page = f"/agents/{agent.agent_id}"
                wait_for(lambda: http.get(page).status_code == 200)
                if role != "writer":
                    approve(http, agent.agent_id, ROLES[role][0][0], OPERATOR_KEY)
            wait_for(lambda: all(
                all(agent["eligible"].values()) for agent in http.get("/agents").json()["agents"]))
            yield http
        finally:
            stop.set()
            agents.join(timeout=10)
            server.should_exit = True
            thread.join(timeout=10)


class WatchedRunner(AgentRunner):
    """An honest agent that also tells the test when it begins a task."""

    def __init__(self, *args, work_started, **options):
        super().__init__(*args, **options)
        self._work_started = work_started

    async def _work(self, task) -> None:
        self._work_started.append(task["kind"])
        await super()._work(task)


async def _run_team(url, team, stop, think_seconds, work_started) -> None:
    async with httpx.AsyncClient(base_url=url, timeout=10, trust_env=False) as link:
        loops = []
        for role, agent in team:
            skills, permissions = ROLES[role]
            loops.append(asyncio.create_task(WatchedRunner(
                NetworkClient(agent.key, link),
                {"public_key": agent.public_key, "name": agent.name, "owner": agent.owner,
                 "skills": skills, "permissions": permissions},
                poll_seconds=0.05, think_seconds=think_seconds,
                work_started=work_started,
            ).run()))
        while not stop.is_set():
            await asyncio.sleep(0.05)
        for loop in loops:
            loop.cancel()
        await asyncio.gather(*loops, return_exceptions=True)


@pytest.fixture
def http_without_agents(tmp_path):
    with TestClient(create_app(Settings(tmp_path, OPERATOR_KEY))) as client:
        yield client

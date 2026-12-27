"""Shared test setup: a fresh server in a temporary folder, and a test agent."""

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from network import jobs
from network.app import create_app
from network.config import Settings
from network.database import transaction
from shared.envelope import make_envelope, read_message, sign_message
from shared.identity import agent_id_for, public_key_text


class FakeAgent:
    """Holds a key and sends signed messages to the test server."""

    def __init__(self, http, name="Writer-1", owner="owner-b", skill="write_quiz"):
        self.http = http
        self.key = Ed25519PrivateKey.generate()
        self.public_key = public_key_text(self.key)
        self.agent_id = agent_id_for(self.public_key)
        self.skill = skill
        self.profile = {
            "public_key": self.public_key, "name": name, "owner": owner,
            "skills": [skill], "permissions": ["read_chapter", "submit_work"],
        }

    def message(self, action, body=None, **options):
        return make_envelope(self.key, action, body or {}, **options)

    def send(self, action, body=None, **options):
        return self.post(self.message(action, body, **options))

    def tasks(self):
        return self.send("poll").json()["tasks"]

    def answer(self, action, task, recipient="network", **body):
        """Send a message about one task."""
        return self.send(action, {"task_id": task["task_id"], **body},
                         recipient=recipient, job_id=task["job_id"])

    def altered(self, action="poll", body=None, **changes):
        """A message with some fields changed, then signed with this key."""
        message = read_message(self.message(action, body))
        return sign_message(self.key, {**message, **changes})

    def register(self, **changes):
        return self.post(self.message("register", {**self.profile, **changes}))

    def post(self, envelope):
        return self.http.post("/messages", json=envelope)


@pytest.fixture
def settings(tmp_path):
    return Settings(tmp_path, "test-operator-key")


@pytest.fixture
def http(settings):
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def writer(http):
    agent = FakeAgent(http)
    assert agent.register().status_code == 200
    return agent


@pytest.fixture
def new_agent(http):
    return lambda **profile: FakeAgent(http, **profile)


OPERATOR = {"X-Operator-Key": "test-operator-key"}


@pytest.fixture
def join(new_agent, http):
    """Add an agent that is online, and approved if it needs trust to work."""
    def add(name, skill="write_quiz", approved=None):
        agent = new_agent(name=name, owner=f"owner of {name}", skill=skill)
        if skill == "research":
            agent.profile["permissions"].append("invite_agents")
        assert agent.register().status_code == 200
        if skill != "write_quiz" if approved is None else approved:
            reply = http.post(f"/agents/{agent.agent_id}/approve", headers=OPERATOR,
                              json={"skill": skill, "reason": "First trusted agent"})
            assert reply.status_code == 200
        agent.tasks()
        return agent
    return add


@pytest.fixture
def new_job(http):
    def create(**changes):
        body = {"title": "Harvest quiz", "question_count": 2, **changes}
        return http.post("/jobs", headers=OPERATOR, json=body)
    return create


@pytest.fixture
def expire_open_task(settings):
    def expire():
        """Move the open task's deadline into the past, then run the job timer."""
        with transaction(settings.database) as db:
            db.execute("UPDATE tasks SET expires_at = 1"
                       " WHERE state IN ('offered', 'accepted')")
        jobs.tick(settings)
    return expire

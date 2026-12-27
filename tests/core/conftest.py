"""Shared test setup: a fresh server in a temporary folder, and a test agent."""

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from network.app import create_app
from network.config import Settings
from shared.envelope import make_envelope, read_message, sign_message
from shared.identity import agent_id_for, public_key_text


class FakeAgent:
    """Holds a key and sends signed messages to the test server."""

    def __init__(self, http, name="Writer-1", owner="owner-b"):
        self.http = http
        self.key = Ed25519PrivateKey.generate()
        self.public_key = public_key_text(self.key)
        self.agent_id = agent_id_for(self.public_key)
        self.profile = {
            "public_key": self.public_key, "name": name, "owner": owner,
            "skills": ["write_quiz"], "permissions": ["read_chapter", "submit_work"],
        }

    def message(self, action, body=None):
        return make_envelope(self.key, action, body or {})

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

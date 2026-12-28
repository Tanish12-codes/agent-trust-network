"""Tools shared by the attacks: identities, HTTP calls and the report."""

import json
import os
import sys
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from dotenv import load_dotenv

from shared.envelope import make_envelope, read_message, sign_message
from shared.identity import agent_id_for, public_key_text
from shared.paths import data_dir

DEFAULT_URL = "http://127.0.0.1:8100"


class AttackError(Exception):
    """The attack could not be carried out properly, so there is no result."""


class Identity:
    """An agent with its own new key. The key is kept in memory only."""

    def __init__(self, name: str, owner: str, skills: tuple = ("write_quiz",)):
        self.name = name
        self.owner = owner
        self.skills = list(skills)
        self.key = Ed25519PrivateKey.generate()
        self.public_key = public_key_text(self.key)
        self.agent_id = agent_id_for(self.public_key)

    def message(
        self, action: str, body: dict, job_id: str | None = None,
        recipient: str = "network",
    ) -> dict:
        return make_envelope(self.key, action, body, recipient, job_id)

    def register_message(self) -> dict:
        permissions = ["read_chapter", "submit_work"]
        if "research" in self.skills:
            permissions.append("invite_agents")
        return self.message("register", {
            "public_key": self.public_key,
            "name": self.name,
            "owner": self.owner,
            "skills": self.skills,
            "permissions": permissions,
        })


def change_and_sign(envelope: dict, key: Ed25519PrivateKey, **changes) -> dict:
    """Change some fields, then sign with this key. A forger uses its own key."""
    return sign_message(key, {**read_message(envelope), **changes})


def change_only(envelope: dict, **changes) -> dict:
    """Change some fields but keep the old signature."""
    payload = json.dumps({**read_message(envelope), **changes})
    return {**envelope, "payload": payload}


@dataclass
class Reply:
    """What the server really answered."""

    status: int
    data: dict

    @property
    def ok(self) -> bool:
        return self.status == 200 and self.data.get("ok") is True

    @property
    def code(self) -> str | None:
        error = self.data.get("error")
        return error.get("code") if isinstance(error, dict) else None

    def __str__(self) -> str:
        if self.ok:
            return f"HTTP {self.status} accepted"
        error = self.data.get("error")
        text = error.get("message") if isinstance(error, dict) else self.data
        return f"HTTP {self.status} {self.code}: {text}"


def call(http, method: str, path: str, **options) -> Reply:
    """Send one request. A server that cannot answer, or that answers with an
    error of its own, means no result. Only a stopped network is passed on."""
    try:
        response = http.request(method, path, **options)
        data = response.json()
    except httpx.HTTPError as error:
        raise AttackError(f"cannot reach the network: {error}") from error
    except ValueError as error:
        raise AttackError(f"{method} {path} did not return JSON") from error
    if not isinstance(data, dict):
        raise AttackError(f"{method} {path} did not return an object")
    reply = Reply(response.status_code, data)
    if reply.status >= 500 and reply.code != "network_stopped":
        raise AttackError(f"the server had a problem: {reply}")
    return reply


def send(http, envelope: dict) -> Reply:
    return call(http, "POST", "/messages", json=envelope)


def must_accept(http, envelope: dict, purpose: str) -> Reply:
    """Send a message that has to work before the attack means anything."""
    reply = send(http, envelope)
    if not reply.ok:
        raise AttackError(f"{purpose} failed: {reply}")
    return reply


def read_agent(http, agent_id: str) -> dict:
    reply = call(http, "GET", f"/agents/{agent_id}")
    if reply.status != 200:
        raise AttackError(f"cannot read agent {agent_id}: {reply}")
    return reply.data


def approve(http, agent_id: str, skill: str, operator_key: str) -> None:
    """Do what the operator does for a first trusted agent: set its trust to 50."""
    reply = call(
        http, "POST", f"/agents/{agent_id}/approve",
        headers={"X-Operator-Key": operator_key},
        json={"skill": skill, "reason": "Setting up a trusted agent before an attack"},
    )
    if reply.status != 200:
        raise AttackError(f"approving {agent_id} failed: {reply}")


def show_trust(agent: dict) -> str:
    """Write trust and failures per skill, such as "write_quiz 5 (0 failures)"."""
    return ", ".join(
        f"{skill} {score} ({agent['failures'][skill]} failures)"
        for skill, score in agent["trust"].items()
    )


@dataclass
class Attempt:
    tried: str
    response: str
    got_through: bool


@dataclass
class Report:
    title: str
    attempts: list[Attempt] = field(default_factory=list)
    reputation: list[str] = field(default_factory=list)
    harm: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        if not self.attempts:
            raise AttackError("nothing was attempted")
        return not self.harm and not any(a.got_through for a in self.attempts)

    def __str__(self) -> str:
        lines = [f"=== {self.title} ===", "", "ATTEMPTED"]
        lines += [f"  {n}. {a.tried}" for n, a in enumerate(self.attempts, 1)]
        lines += ["", "NETWORK RESPONSE"]
        lines += [f"  {n}. {a.response}" for n, a in enumerate(self.attempts, 1)]
        lines += ["", "REPUTATION BEFORE AND AFTER"]
        lines += [f"  {line}" for line in self.reputation]
        lines += ["", f"RESULT: {'BLOCKED' if self.blocked else 'GOT THROUGH'}"]
        lines += [
            f"  Attempt {n} worked: {a.tried}"
            for n, a in enumerate(self.attempts, 1) if a.got_through
        ]
        lines += [f"  Harm: {line}" for line in self.harm]
        lines += [f"  Note: {line}" for line in self.notes]
        return "\n".join(lines)


def run_from_command_line(attack) -> None:
    """Run one attack on the local network and print its report.

    The operator key sets up the victim. The attacker never uses it.
    Exit code: 0 blocked, 1 got through, 2 no result.
    """
    load_dotenv(data_dir() / ".env")
    url = os.environ.get("ATN_URL", DEFAULT_URL)
    if urlsplit(url).hostname not in ("127.0.0.1", "localhost"):
        print("STOPPED: attacks run only against this computer.", file=sys.stderr)
        raise SystemExit(2)
    try:
        # trust_env=False ignores proxy settings, so nothing leaves this computer.
        with httpx.Client(base_url=url, timeout=10, trust_env=False) as http:
            report = attack(http, os.environ.get("ATN_OPERATOR_KEY"))
        print(report)
    except AttackError as error:
        print(f"NO RESULT: {error}", file=sys.stderr)
        raise SystemExit(2) from None
    raise SystemExit(0 if report.blocked else 1)

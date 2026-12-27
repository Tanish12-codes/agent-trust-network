"""Agent profiles: who is in the network, what they can do and may do."""

import json
import time

from network.errors import ApiError
from network.events import add_event

SKILLS = {"research", "write_quiz", "check_quiz"}
PERMISSIONS = {"read_chapter", "submit_work", "invite_agents"}
TRUSTED = 40

# Work that needs trust first. Writers are ranked instead, so new ones can start.
TRUSTED_ONLY = {"research", "check_quiz"}


def register(db, sender: str, body: dict) -> dict:
    """Add an agent. The caller has already proved the sender owns the key."""
    profile = _read_profile(body)
    known = find_agent(db, sender)
    if known:
        if any(known[name] != value for name, value in profile.items()):
            raise ApiError(
                "profile_locked", "This key is registered with a different profile"
            )
        return known

    db.execute(
        "INSERT INTO agents (agent_id, public_key, name, owner, skills,"
        " permissions, registered_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (sender, profile["public_key"], profile["name"], profile["owner"],
         json.dumps(profile["skills"]), json.dumps(profile["permissions"]),
         int(time.time())),
    )
    # Everyone starts at 0, so registering again with a new key gains no trust.
    db.executemany(
        "INSERT INTO skill_trust (agent_id, skill) VALUES (?, ?)",
        [(sender, skill) for skill in profile["skills"]],
    )
    add_event(
        db, "agent_registered", f"{profile['name']} joined the network",
        "It proved it holds the private key for this ID",
        actor=sender, subject=sender,
        data={"owner": profile["owner"], "skills": profile["skills"]},
    )
    return find_agent(db, sender)


def find_agent(db, agent_id: str) -> dict | None:
    """Return the stored agent with its lists decoded, or None."""
    row = db.execute("SELECT * FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
    return _from_row(db, row) if row else None


def list_agents(db, skill: str | None = None) -> list[dict]:
    rows = db.execute("SELECT * FROM agents ORDER BY registered_at, agent_id")
    agents = [_from_row(db, row) for row in rows]
    return [agent for agent in agents if skill is None or skill in agent["skills"]]


def mark_seen(db, agent_id: str) -> None:
    db.execute(
        "UPDATE agents SET last_seen = ? WHERE agent_id = ?",
        (int(time.time()), agent_id),
    )


def public_view(agent: dict, online_seconds: int) -> dict:
    """Return the agent as the API shows it."""
    last_seen = agent["last_seen"]
    online = last_seen is not None and time.time() - last_seen <= online_seconds
    eligible = {
        skill: agent["status"] == "active" and online and _qualifies(agent, skill)
        for skill in agent["skills"]
    }
    shown = ("agent_id", "name", "owner", "public_key", "skills",
             "permissions", "status", "pause_id", "trust", "failures",
             "active_jobs")
    return {
        **{name: agent[name] for name in shown},
        "online": online,
        "eligible": eligible,
    }


def _qualifies(agent: dict, skill: str) -> bool:
    """True if its owner allows this work, and it is trusted where that matters."""
    needed = {"read_chapter", "submit_work"}
    if skill == "research":
        needed.add("invite_agents")
    trusted = skill not in TRUSTED_ONLY or agent["trust"][skill] >= TRUSTED
    return trusted and needed <= set(agent["permissions"])


def _read_profile(body: dict) -> dict:
    if set(body) != {"public_key", "name", "owner", "skills", "permissions"}:
        raise ApiError("malformed", "A profile must have exactly the agreed fields")
    for name in ("name", "owner"):
        value = body[name]
        if not isinstance(value, str) or not value.strip() or len(value) > 60:
            raise ApiError("malformed", f"{name} must be text of 1 to 60 characters")
    return {
        "public_key": body["public_key"],
        "name": body["name"].strip(),
        "owner": body["owner"].strip(),
        "skills": _read_choices("skills", body["skills"], SKILLS),
        "permissions": _read_choices("permissions", body["permissions"], PERMISSIONS),
    }


def _read_choices(label: str, values, allowed: set[str]) -> list[str]:
    if (
        not isinstance(values, list)
        or not all(isinstance(value, str) for value in values)
        or not set(values) <= allowed
    ):
        raise ApiError("malformed", f"{label} may only use: {', '.join(sorted(allowed))}")
    if label == "skills" and not values:
        raise ApiError("malformed", "An agent needs at least one skill")
    return sorted(set(values))


def _from_row(db, row) -> dict:
    agent = dict(row)
    scores = db.execute(
        "SELECT * FROM skill_trust WHERE agent_id = ? ORDER BY skill",
        (agent["agent_id"],),
    ).fetchall()
    agent["trust"] = {score["skill"]: score["score"] for score in scores}
    agent["failures"] = {score["skill"]: score["failures"] for score in scores}
    agent["active_jobs"] = db.execute(
        "SELECT COUNT(*) FROM tasks"
        " WHERE agent_id = ? AND state IN ('offered', 'accepted')",
        (agent["agent_id"],),
    ).fetchone()[0]
    agent["skills"] = json.loads(agent["skills"])
    agent["permissions"] = json.loads(agent["permissions"])
    return agent

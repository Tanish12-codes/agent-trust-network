"""Trust scores. Only this file changes them, and it never asks an LLM."""

import json

from network import registry
from network.errors import ApiError
from network.events import add_event

APPROVED_SCORE = 50


def approve(db, agent_id: str, skill: str, reason: str) -> dict:
    """The operator vouches for an agent. It works once per agent and skill, so
    sending it again cannot undo trust the agent has lost since."""
    agent = registry.find_agent(db, agent_id)
    if agent is None:
        raise ApiError("not_found", "No agent has this ID")
    if skill not in agent["skills"]:
        raise ApiError("malformed", "The agent does not have this skill")

    before = agent["trust"][skill]
    after = max(before, APPROVED_SCORE)
    changed = db.execute(
        "UPDATE skill_trust SET score = ?, approved = 1"
        " WHERE agent_id = ? AND skill = ? AND approved = 0",
        (after, agent_id, skill),
    ).rowcount
    if changed:
        add_event(
            db, "agent_approved", f"The operator approved {agent['name']} for {skill}",
            reason, actor="operator", subject=agent_id,
            data={"skill": skill, "change": after - before, "trust_after": after},
        )
    return registry.find_agent(db, agent_id)


def history(db, agent_id: str) -> list[dict]:
    """Every change to this agent's trust, oldest first, read from the log."""
    rows = db.execute(
        "SELECT * FROM events WHERE subject = ?"
        " AND type IN ('agent_approved', 'trust_changed') ORDER BY seq",
        (agent_id,),
    )
    entries = []
    for row in rows:
        data = json.loads(row["data"])
        entries.append({
            "job_id": row["job_id"], "skill": data["skill"],
            "change": data["change"], "trust_after": data["trust_after"],
            "partner": data.get("partner"), "reason": row["why"],
            "event_seq": row["seq"],
        })
    return entries

"""Trust scores. Only this file changes them, and it never asks an LLM."""

import json

from network import registry
from network.errors import ApiError
from network.events import add_event

APPROVED_SCORE = 50
GAIN = 5

# Less than registry.TRUSTED, so one dishonest partner can never make anyone trusted.
MOST_FROM_ONE_PARTNER = 15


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


def reward(db, job_id: str, workers: list[tuple]) -> None:
    """Reward agents for a completed job.

    workers holds (agent ID, skill, partner ID, partner's skill). Every limit is
    worked out before any score moves, so the order makes no difference.
    """
    rewards = [(worker, *_gain_for(db, *worker)) for worker in workers]
    for (agent_id, skill, partner, _), points, reason in rewards:
        change(db, job_id, agent_id, skill, points, reason, partner)


def _gain_for(db, agent_id, skill, partner_id, partner_skill) -> tuple[int, str]:
    """Return the points this partner may give, and why."""
    agent = registry.find_agent(db, agent_id)
    partner = registry.find_agent(db, partner_id)
    if partner["trust"][partner_skill] < registry.TRUSTED:
        return 0, f"No gain: its partner {partner['name']} is not trusted"
    if partner["owner"] == agent["owner"]:
        return 0, f"No gain: its partner {partner['name']} has the same owner"

    given = db.execute(
        "SELECT COALESCE(SUM(change), 0) FROM trust_changes"
        " WHERE agent_id = ? AND skill = ? AND partner = ? AND change > 0",
        (agent_id, skill, partner_id),
    ).fetchone()[0]
    points = min(GAIN, MOST_FROM_ONE_PARTNER - given)
    if points <= 0:
        return 0, (f"No gain: its partner {partner['name']} already gave"
                   f" the most it can, {MOST_FROM_ONE_PARTNER}")
    return points, "The job was completed and its quiz passed the code checks"


def change(db, job_id, agent_id, skill, points, reason, partner=None) -> None:
    """Apply one gain or loss, unless this job already changed this agent."""
    is_first = db.execute(
        "INSERT OR IGNORE INTO trust_changes (job_id, agent_id, skill, change, partner)"
        " VALUES (?, ?, ?, ?, ?)", (job_id, agent_id, skill, points, partner),
    ).rowcount
    if not is_first:
        return

    agent = registry.find_agent(db, agent_id)
    before = agent["trust"][skill]
    after = max(0, min(100, before + points))
    db.execute(
        "UPDATE skill_trust SET score = ?, failures = failures + ?"
        " WHERE agent_id = ? AND skill = ?",
        (after, 1 if points < 0 else 0, agent_id, skill),
    )
    add_event(
        db, "trust_changed", f"{agent['name']}: {skill} trust {before} to {after}", reason,
        actor="network", subject=agent_id, job_id=job_id,
        data={"skill": skill, "change": after - before, "trust_after": after,
              "partner": partner},
    )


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

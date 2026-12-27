"""The one rule for choosing between agents. See CONTRACT.md, section 6.

The network and the Researcher both use it. It is plain code, never an LLM.
"""

import hashlib


def rank(agents: list[dict], skill: str, job_id: str) -> list[dict]:
    """Return the agents, best first."""
    return sorted(agents, key=lambda agent: _keys(agent, skill, job_id))


def explain(ranked: list[dict], skill: str, job_id: str) -> str:
    """Say in words why the first agent won."""
    best = ranked[0]
    score = f"{skill} trust {best['trust'][skill]}"
    if len(ranked) == 1:
        return f"The only eligible agent, with {score}"

    reasons = (
        "highest trust", "same trust, but fewer failures",
        "same trust and failures, but fewer active jobs",
        "tied on everything, so the job's hash decided",
    )
    pairs = zip(_keys(best, skill, job_id), _keys(ranked[1], skill, job_id), reasons)
    reason = next(reason for first, second, reason in pairs if first != second)
    return f"Best of {len(ranked)} eligible agents, with {score}: {reason}"


def _keys(agent: dict, skill: str, job_id: str) -> tuple:
    # The job ID is random and made after agents join, so nobody can prepare an
    # ID that wins ties.
    tie_break = hashlib.sha256(f"{job_id}:{agent['agent_id']}".encode()).hexdigest()
    return (-agent["trust"][skill], agent["failures"][skill],
            agent["active_jobs"], tie_break)

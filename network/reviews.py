"""Reviews between agents that finished a job together. See CONTRACT.md, section 8.

Reviews are only shown. They never change trust, so fake ones gain nothing and
bad ones cannot sink a rival.
"""

import time

from network import jobs, registry
from network.errors import ApiError
from network.events import add_event


def add_review(db, message: dict) -> dict:
    reviewer, job_id, body = message["sender"], message["job_id"], message["body"]
    if set(body) != {"subject", "rating", "comment"}:
        raise ApiError("malformed", "The body must have exactly the agreed fields")
    subject, rating = body["subject"], body["rating"]
    comment = jobs.read_text(body, "comment")
    if not isinstance(subject, str) or type(rating) is not int or not 1 <= rating <= 5:
        raise ApiError("malformed", "A review needs a subject and a rating from 1 to 5")

    problem = _find_problem(db, job_id, reviewer, subject)
    if problem:
        raise ApiError("review_not_allowed", problem)
    is_first = db.execute(
        "INSERT OR IGNORE INTO reviews (job_id, reviewer, subject, rating, comment, time)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (job_id, reviewer, subject, rating, comment, int(time.time())),
    ).rowcount
    if not is_first:
        raise ApiError("already_reviewed", "This review was already given")

    add_event(
        db, "review_added",
        f"{jobs.agent_name(db, reviewer)} gave {jobs.agent_name(db, subject)}"
        f" {rating} out of 5",
        "Both finished this job together. Reviews never change trust",
        actor=reviewer, subject=subject, job_id=job_id,
        data={"rating": rating, "agent_reason": comment},
    )
    return {}


def reviews_of(db, agent_id: str) -> list[dict]:
    rows = db.execute(
        "SELECT job_id, reviewer, rating, comment, time FROM reviews"
        " WHERE subject = ? ORDER BY rowid", (agent_id,))
    return [dict(row) for row in rows]


def _find_problem(db, job_id, reviewer: str, subject: str) -> str | None:
    """Return why this review is not allowed, or None if it is."""
    job = db.execute("SELECT state FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    if job is None or job["state"] != "completed":
        return "Only a completed job can be reviewed"
    workers = {
        row["agent_id"] for row in db.execute(
            "SELECT agent_id FROM tasks WHERE job_id = ? AND state = 'done'", (job_id,))
    }
    if reviewer not in workers or subject not in workers:
        return "Both agents must have done accepted work in this job"
    owners = [registry.find_agent(db, agent)["owner"] for agent in (reviewer, subject)]
    if reviewer == subject or owners[0] == owners[1]:
        return "An agent cannot review itself or an agent with the same owner"
    return None

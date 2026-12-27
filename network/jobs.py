"""Jobs and the tasks inside them. See CONTRACT.md, section 6.

A job has at most one open task at a time. Each assignment is a new task with a
new ID, so a late answer to an old one is refused. Every function here runs
inside the caller's transaction.
"""

import hashlib
import json
import secrets
import time
from pathlib import Path

from network import registry
from network.config import Settings
from network.database import reading, transaction
from network.errors import ApiError
from network.events import add_event
from shared.ranking import explain, rank
from shared.text import split_sentences, words

SAMPLE_CHAPTER = Path(__file__).resolve().parent.parent / "data" / "chapter.txt"
ACTIVE_STATES = ("researching", "inviting", "writing", "checking")
SKILL_FOR = {"research": "research", "write": "write_quiz", "check": "check_quiz"}


# --- Creating and reading jobs ---

def create_job(db, settings, title: str, question_count: int, chapter: str | None):
    chapter = chapter or SAMPLE_CHAPTER.read_text("utf-8").strip()
    if not split_sentences(chapter):
        raise ApiError("malformed", "The chapter has no sentences")
    job_id = f"job_{secrets.token_hex(6)}"
    db.execute(
        "INSERT INTO jobs (job_id, title, chapter, question_count, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (job_id, title, chapter, question_count, int(time.time())),
    )
    add_event(
        db, "job_created", f"New job: {title}", "The operator asked for a quiz",
        actor="operator", job_id=job_id, data={"question_count": question_count},
    )
    _advance(db, settings, job_id)
    return find_job(db, job_id)


def find_job(db, job_id: str) -> dict:
    row = db.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    if row is None:
        raise ApiError("not_found", "No job has this ID")
    return dict(row)


def list_jobs(db) -> list[dict]:
    return [dict(row) for row in db.execute("SELECT * FROM jobs ORDER BY number DESC")]


def public_view(job: dict) -> dict:
    """Return the job as the API shows it. The quiz stays private until the end."""
    shown = ("job_id", "title", "state", "reason", "question_count", "created_at",
             "researcher", "writer", "checker", "writer_attempts")
    return {
        **{name: job[name] for name in shown},
        "verification": None, "concerns": [], "quiz": None,  # Build step 3.
    }


# --- What agents see and do ---

def open_tasks(db, settings: Settings, agent_id: str) -> list[dict]:
    rows = db.execute(
        "SELECT * FROM tasks WHERE agent_id = ? AND state IN ('offered', 'accepted')"
        " AND expires_at > ? ORDER BY rowid",
        (agent_id, time.time()),
    ).fetchall()
    return [_task_view(db, settings, dict(row)) for row in rows]


def accept(db, settings: Settings, message: dict) -> dict:
    task = _own_task(db, message)
    if task["state"] == "accepted":
        return {"task": _task_view(db, settings, task), "duplicate": True}
    _require_open(task, "offered")

    db.execute(
        "UPDATE tasks SET state = 'accepted', expires_at = ? WHERE task_id = ?",
        (int(time.time()) + settings.task_seconds, task["task_id"]),
    )
    if task["kind"] == "research":
        _update_job(db, task["job_id"], researcher=task["agent_id"])
    elif task["kind"] == "write":
        job = find_job(db, task["job_id"])
        _update_job(db, task["job_id"], state="writing", writer=task["agent_id"],
                    writer_attempts=job["writer_attempts"] + 1)
    add_event(
        db, "task_accepted", f"{_name(db, task['agent_id'])} accepted a {task['kind']} task",
        "The offer was made to this agent and was still open", actor=task["agent_id"], job_id=task["job_id"],
        data={"task_id": task["task_id"]},
    )
    return {"task": _task_view(db, settings, _find_task(db, task["task_id"]))}


def decline(db, settings: Settings, message: dict) -> dict:
    task = _own_task(db, message, "reason")
    reason = _read_text(message["body"], "reason")
    _require_open(task, "offered")
    _close_task(db, task, "declined")
    add_event(
        db, "task_declined", f"{_name(db, task['agent_id'])} declined a {task['kind']} task",
        "The agent gave its own reason", actor=task["agent_id"], job_id=task["job_id"],
        data={"task_id": task["task_id"], "agent_reason": reason},
    )
    _advance(db, settings, task["job_id"])
    return {}


def submit(db, settings: Settings, message: dict, envelope: dict) -> dict:
    """Take a finished result. The result, the job and the log change together."""
    task = _own_task(db, message, "result", "mode", "why")
    body = message["body"]
    why = _read_text(body, "why")
    if body["mode"] not in ("mock", "llm"):
        raise ApiError("malformed", "mode must be mock or llm")

    fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    if task["result_hash"] == fingerprint:
        outcome = "accepted" if task["state"] == "done" else "rejected"
        return {"outcome": outcome, "duplicate": True}
    _require_open(task, "accepted")

    if task["kind"] != "research":
        raise ApiError("not_built", "Writing and checking arrive in build step 3")
    problem = _find_fact_problem(find_job(db, task["job_id"])["chapter"], body["result"])
    _close_task(db, task, "failed" if problem else "done", fingerprint)
    if problem:
        _update_job(db, task["job_id"], researcher=None)
    else:
        _update_job(db, task["job_id"], state="inviting",
                    facts_message=json.dumps(envelope))
    add_event(
        db, "result_rejected" if problem else "result_accepted",
        f"{_name(db, task['agent_id'])} submitted facts",
        problem or "Every quote is a whole sentence of the chapter",
        actor=task["agent_id"], job_id=task["job_id"],
        data={"task_id": task["task_id"], "mode": body["mode"], "agent_reason": why},
    )
    _advance(db, settings, task["job_id"])
    return {"outcome": "rejected" if problem else "accepted"}


def invite(db, settings: Settings, message: dict, envelope: dict) -> dict:
    """The Researcher's own choice of Writer. The network checks that the Writer
    is eligible and logs whether the choice followed the ranking."""
    task = _own_task(db, message, "reason")
    reason = _read_text(message["body"], "reason")
    if task["kind"] != "invite":
        raise ApiError("malformed", "This is not an invite task")
    _require_open(task, "accepted")

    job_id, writer = task["job_id"], message["recipient"]
    ranked = rank(_candidates(db, settings, job_id, "write"), "write_quiz", job_id)
    if writer not in [agent["agent_id"] for agent in ranked]:
        raise ApiError("agent_not_eligible", "This Writer cannot take the job")

    best = ranked[0]
    followed_rule = writer == best["agent_id"]
    _close_task(db, task, "done")
    add_event(
        db, "agent_chosen",
        f"{_name(db, task['agent_id'])} invited {_name(db, writer)}",
        explain(ranked, "write_quiz", job_id) if followed_rule
        else f"The Researcher ignored the ranking, which prefers {best['name']}",
        actor=task["agent_id"], subject=writer, job_id=job_id,
        data={"skill": "write_quiz", "followed_rule": followed_rule,
              "candidates": _summary(ranked, "write_quiz"), "agent_reason": reason},
    )
    _offer(db, settings, job_id, "write", writer, invitation=json.dumps(envelope))
    return {"followed_rule": followed_rule}


# --- Moving jobs along ---

def tick(settings: Settings) -> None:
    """Expire silent agents' tasks and give out new ones. Runs every second."""
    marks = ", ".join("?" * len(ACTIVE_STATES))
    with reading(settings.database) as db:
        rows = db.execute(
            f"SELECT job_id FROM jobs WHERE state IN ({marks}) ORDER BY number",
            ACTIVE_STATES,
        ).fetchall()
    for row in rows:
        with transaction(settings.database) as db:
            _expire_task(db, row["job_id"])
            _advance(db, settings, row["job_id"])


def _advance(db, settings: Settings, job_id: str) -> None:
    """If the job has no open task, start the next one."""
    job = find_job(db, job_id)
    if job["state"] not in ("researching", "inviting") or _open_task(db, job_id):
        return

    if job["state"] == "inviting" and not _can_still_invite(db, settings, job):
        _update_job(db, job_id, state="researching", researcher=None, facts_message=None)
        job = find_job(db, job_id)

    kind = "research" if job["state"] == "researching" else "write"
    skill = SKILL_FOR[kind]
    ranked = rank(_candidates(db, settings, job_id, kind), skill, job_id)
    if not ranked:
        _wait_or_fail(db, settings, job, skill)
        return

    _update_job(db, job_id, waiting_since=None)
    if kind == "write":
        # Eligible Writers exist, so ask the Researcher to choose one.
        _add_task(db, job_id, "invite", job["researcher"], "accepted",
                  settings.task_seconds)
        return
    best = ranked[0]
    add_event(
        db, "agent_chosen", f"The network chose {best['name']} to research",
        explain(ranked, skill, job_id), actor="network", subject=best["agent_id"],
        job_id=job_id,
        data={"skill": skill, "followed_rule": True,
              "candidates": _summary(ranked, skill)},
    )
    _offer(db, settings, job_id, kind, best["agent_id"])


def _candidates(db, settings: Settings, job_id: str, kind: str) -> list[dict]:
    """Eligible agents that have not already dropped out of this job."""
    skill = SKILL_FOR[kind]
    used = {
        row["agent_id"] for row in db.execute(
            "SELECT agent_id FROM tasks WHERE job_id = ?"
            " AND state IN ('failed', 'expired', 'declined', 'cancelled')", (job_id,))
    }
    if kind == "write":
        used.add(find_job(db, job_id)["researcher"])
    views = [
        registry.public_view(agent, settings.online_seconds)
        for agent in registry.list_agents(db, skill) if agent["agent_id"] not in used
    ]
    return [view for view in views if view["eligible"][skill]]


def _can_still_invite(db, settings: Settings, job: dict) -> bool:
    """False if the Researcher has gone away or failed to invite in time."""
    return job["researcher"] in [
        agent["agent_id"] for agent in _candidates(db, settings, job["job_id"], "research")
    ]


def _wait_or_fail(db, settings: Settings, job: dict, skill: str) -> None:
    now = int(time.time())
    if job["waiting_since"] is None:
        _update_job(db, job["job_id"], waiting_since=now)
    elif now - job["waiting_since"] >= settings.no_agent_seconds:
        _update_job(db, job["job_id"], state="failed", reason="no_eligible_agent")
        add_event(
            db, "job_failed", f"The job failed: {job['title']}",
            f"No eligible agent for {skill} appeared in {settings.no_agent_seconds} seconds",
            actor="network", job_id=job["job_id"], data={"reason": "no_eligible_agent"},
        )


def _expire_task(db, job_id: str) -> None:
    task = _open_task(db, job_id)
    if task is None or task["expires_at"] > time.time():
        return
    _close_task(db, task, "expired")
    if task["kind"] == "write" and task["state"] == "accepted":
        _update_job(db, job_id, state="inviting", writer=None)
    answered = task["state"] == "accepted"
    add_event(
        db, "task_expired", f"{_name(db, task['agent_id'])} lost its {task['kind']} task",
        "It accepted the task but did not deliver in time" if answered
        else "It did not answer the offer in time",
        actor="network", subject=task["agent_id"], job_id=job_id,
        data={"task_id": task["task_id"], "was_accepted": answered},
    )


# --- Tasks ---

def _offer(db, settings, job_id, kind, agent_id, invitation=None) -> None:
    task_id = _add_task(db, job_id, kind, agent_id, "offered",
                        settings.offer_seconds, invitation)
    add_event(
        db, "task_offered", f"{_name(db, agent_id)} was offered a {kind} task",
        "The Researcher invited it" if kind == "write" else "The network chose it",
        actor="network", subject=agent_id, job_id=job_id, data={"task_id": task_id},
    )


def _add_task(db, job_id, kind, agent_id, state, seconds, invitation=None) -> str:
    task_id = f"task_{secrets.token_hex(6)}"
    attempt = 1 + db.execute(
        "SELECT COUNT(*) FROM tasks WHERE job_id = ? AND kind = ?", (job_id, kind)
    ).fetchone()[0]
    db.execute(
        "INSERT INTO tasks (task_id, job_id, agent_id, kind, state, attempt,"
        " expires_at, invitation) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (task_id, job_id, agent_id, kind, state, attempt,
         int(time.time()) + seconds, invitation),
    )
    return task_id


def _find_task(db, task_id) -> dict | None:
    row = db.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


def _open_task(db, job_id: str) -> dict | None:
    row = db.execute(
        "SELECT * FROM tasks WHERE job_id = ? AND state IN ('offered', 'accepted')",
        (job_id,),
    ).fetchone()
    return dict(row) if row else None


def _own_task(db, message: dict, *other_fields: str) -> dict:
    """Return the task named in the message, if it belongs to the sender."""
    body = message["body"]
    if set(body) != {"task_id", *other_fields} or not isinstance(body["task_id"], str):
        raise ApiError("malformed", "The body must have exactly the agreed fields")
    task = _find_task(db, body["task_id"])
    if task is None:
        raise ApiError("not_found", "No task has this ID")
    if task["agent_id"] != message["sender"]:
        raise ApiError("not_your_task", "This task was given to another agent")
    if task["job_id"] != message["job_id"]:
        raise ApiError("malformed", "job_id does not match the task")
    return task


def _require_open(task: dict, state: str) -> None:
    if task["state"] != state or task["expires_at"] <= time.time():
        raise ApiError("task_closed", f"The task is not open as {state} any more")


def _close_task(db, task: dict, state: str, result_hash: str | None = None) -> None:
    db.execute(
        "UPDATE tasks SET state = ?, result_hash = ? WHERE task_id = ?",
        (state, result_hash, task["task_id"]),
    )


def _task_view(db, settings: Settings, task: dict) -> dict:
    """Return the task as its agent sees it, with only the input it may have."""
    job = find_job(db, task["job_id"])
    details = {}
    if task["invitation"]:
        details["invitation"] = json.loads(task["invitation"])
    if task["kind"] == "invite":
        details["candidates"] = _candidates(db, settings, task["job_id"], "write")
        details["newcomer_turn"] = False  # Newcomer jobs come later.
    elif task["state"] == "accepted":
        details["chapter"] = job["chapter"]
        details["question_count"] = job["question_count"]
        if task["kind"] == "write":
            details["facts_message"] = json.loads(job["facts_message"])
    shown = ("task_id", "job_id", "attempt", "kind", "state", "expires_at")
    return {**{name: task[name] for name in shown}, "input": details}


# --- Small helpers ---

def _find_fact_problem(chapter: str, result) -> str | None:
    """Return why the facts fail the code checks, or None if they pass."""
    facts = result.get("facts") if isinstance(result, dict) else None
    if not isinstance(facts, list) or not facts:
        return "There are no facts"
    sentences = {words(sentence) for sentence in split_sentences(chapter)}
    for fact in facts:
        if not isinstance(fact, dict) or set(fact) != {"fact", "source_quote"} or not all(
            isinstance(value, str) and words(value) for value in fact.values()
        ):
            return "A fact is not in the agreed form"
        if words(fact["source_quote"]) not in sentences:
            return "A quote is not a whole sentence of the chapter"
    return None


def _read_text(body: dict, name: str) -> str:
    value = body[name]
    if not isinstance(value, str) or not value.strip() or len(value) > 500:
        raise ApiError("malformed", f"{name} must be text of 1 to 500 characters")
    return value


def _update_job(db, job_id: str, **values) -> None:
    # The column names come from this file, never from a message.
    columns = ", ".join(f"{name} = ?" for name in values)
    db.execute(f"UPDATE jobs SET {columns} WHERE job_id = ?", (*values.values(), job_id))


def _name(db, agent_id: str) -> str:
    return registry.find_agent(db, agent_id)["name"]


def _summary(agents: list[dict], skill: str) -> list[dict]:
    return [
        {"agent_id": agent["agent_id"], "name": agent["name"],
         "trust": agent["trust"][skill], "failures": agent["failures"][skill],
         "active_jobs": agent["active_jobs"]}
        for agent in agents
    ]

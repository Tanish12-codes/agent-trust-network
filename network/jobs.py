"""Jobs and the tasks inside them. See CONTRACT.md, section 6.

A job has at most one open task at a time. Each assignment is a new task with a
new ID, so a late answer to an old one is refused. Every function here runs
inside the caller's transaction.
"""

import json
import math
import secrets
import time
from pathlib import Path

from network import registry, trust
from network.config import Settings
from network.database import reading, transaction
from network.errors import ApiError
from network.events import add_event
from shared.envelope import read_message
from shared.ranking import explain, rank
from shared.text import gap_answers

SAMPLE_CHAPTER = Path(__file__).resolve().parent.parent / "data" / "chapter.txt"
ACTIVE_STATES = ("researching", "inviting", "writing", "checking")

# The kind of agent a job looks for in each state.
STARTS_WITH = {"researching": "research", "inviting": "write", "checking": "check"}
SKILL_FOR = {"research": "research", "invite": "research",
             "write": "write_quiz", "check": "check_quiz"}
MAX_WRITER_ATTEMPTS = 3
MISSED_DEADLINE = -5
MOST_HALTED = 50

# Every fifth small job goes to a new Writer first, so newcomers get a chance.
NEWCOMER_EVERY = 5
SMALL_JOB = 3


# --- Creating and reading jobs ---

def create_job(db, settings, title: str, question_count: int, chapter: str | None):
    chapter = chapter or SAMPLE_CHAPTER.read_text("utf-8").strip()
    possible = len(gap_answers(chapter))
    if possible < question_count:
        raise ApiError("malformed", f"The chapter supports only {possible} questions, not"
                       f" {question_count}. It needs more different sentences or words")
    job_id = f"job_{secrets.token_hex(6)}"
    earlier = db.execute(
        "SELECT COUNT(*) FROM jobs WHERE question_count <= ?", (SMALL_JOB,)
    ).fetchone()[0]
    newcomer_turn = question_count <= SMALL_JOB and (earlier + 1) % NEWCOMER_EVERY == 0
    db.execute(
        "INSERT INTO jobs (job_id, title, chapter, question_count, created_at,"
        " newcomer_turn) VALUES (?, ?, ?, ?, ?, ?)",
        (job_id, title, chapter, question_count, int(time.time()), newcomer_turn),
    )
    add_event(
        db, "job_created", f"New job: {title}", "The operator asked for a quiz",
        actor="operator", job_id=job_id, data={"question_count": question_count},
    )
    advance(db, settings, job_id)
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
        "verification": json.loads(job["verification"] or "null"),
        "concerns": json.loads(job["concerns"]),
        "quiz": quiz_in(job) if job["state"] == "completed" else None,
    }


def quiz_in(job: dict) -> dict:
    """Read the quiz out of the Writer's signed message."""
    return read_message(json.loads(job["quiz_message"]))["body"]["result"]


# --- What agents see and do ---

def open_tasks(db, settings: Settings, agent_id: str) -> list[dict]:
    rows = db.execute(
        "SELECT * FROM tasks WHERE agent_id = ? AND state IN ('offered', 'accepted')"
        " AND expires_at > ? ORDER BY rowid",
        (agent_id, time.time()),
    ).fetchall()
    return [_task_view(db, settings, dict(row)) for row in rows]


def accept(db, settings: Settings, message: dict) -> dict:
    task = own_task(db, message)
    if task["state"] == "accepted":
        return {"task": _task_view(db, settings, task), "duplicate": True}
    require_open(task, "offered")

    db.execute(
        "UPDATE tasks SET state = 'accepted', expires_at = ? WHERE task_id = ?",
        (_deadline(settings.task_seconds), task["task_id"]),
    )
    if task["kind"] == "research":
        update_job(db, task["job_id"], researcher=task["agent_id"])
    elif task["kind"] == "write":
        job = find_job(db, task["job_id"])
        update_job(db, task["job_id"], state="writing", writer=task["agent_id"],
                    writer_attempts=job["writer_attempts"] + 1)
    elif task["kind"] == "check":
        update_job(db, task["job_id"], checker=task["agent_id"])
    add_event(
        db, "task_accepted", f"{agent_name(db, task['agent_id'])} accepted a {task['kind']} task",
        "The offer was made to this agent and was still open", actor=task["agent_id"], job_id=task["job_id"],
        data={"task_id": task["task_id"]},
    )
    return {"task": _task_view(db, settings, _find_task(db, task["task_id"]))}


def decline(db, settings: Settings, message: dict) -> dict:
    task = own_task(db, message, "reason")
    reason = read_text(message["body"], "reason")
    require_open(task, "offered")
    close_task(db, task, "declined")
    add_event(
        db, "task_declined", f"{agent_name(db, task['agent_id'])} declined a {task['kind']} task",
        "The agent gave its own reason", actor=task["agent_id"], job_id=task["job_id"],
        data={"task_id": task["task_id"], "agent_reason": reason},
    )
    advance(db, settings, task["job_id"])
    return {}


def invite(db, settings: Settings, message: dict, envelope: dict) -> dict:
    """The Researcher's own choice of Writer. The network checks that the Writer
    is eligible and logs whether the choice followed the ranking."""
    task = own_task(db, message, "reason")
    reason = read_text(message["body"], "reason")
    if task["kind"] != "invite":
        raise ApiError("malformed", "This is not an invite task")
    require_open(task, "accepted")

    job_id, writer = task["job_id"], message["recipient"]
    ranked = rank(_candidates(db, settings, job_id, "write"), "write_quiz", job_id)
    if writer not in [agent["agent_id"] for agent in ranked]:
        raise ApiError("agent_not_eligible", "This Writer cannot take the job")

    best = ranked[0]
    followed_rule = writer == best["agent_id"]
    why = explain(ranked, "write_quiz", job_id)
    newcomer_turn = _is_newcomer_turn(db, find_job(db, job_id)) and _is_newcomer(db, best)
    if newcomer_turn:
        why = f"Every fifth small job goes to a newcomer first. {why}"
    close_task(db, task, "done")
    add_event(
        db, "agent_chosen",
        f"{agent_name(db, task['agent_id'])} invited {agent_name(db, writer)}",
        why if followed_rule
        else f"The Researcher ignored the ranking, which prefers {best['name']}",
        actor=task["agent_id"], subject=writer, job_id=job_id,
        data={"skill": "write_quiz", "followed_rule": followed_rule,
              "newcomer_turn": newcomer_turn,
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
            advance(db, settings, row["job_id"])


def advance(db, settings: Settings, job_id: str) -> None:
    """If the job has no open task, start the next one."""
    job = find_job(db, job_id)
    if job["state"] not in STARTS_WITH or _open_task(db, job_id):
        return
    if job["state"] == "inviting" and job["writer_attempts"] >= MAX_WRITER_ATTEMPTS:
        _fail_job(db, job, "writer_attempts_used",
                  f"{MAX_WRITER_ATTEMPTS} Writers tried and none succeeded")
        return

    if job["state"] == "inviting" and not _can_still_invite(db, settings, job):
        update_job(db, job_id, state="researching", researcher=None, facts_message=None)
        job = find_job(db, job_id)

    kind = STARTS_WITH[job["state"]]
    skill = SKILL_FOR[kind]
    ranked = rank(_candidates(db, settings, job_id, kind), skill, job_id)
    if not ranked:
        _wait_or_fail(db, settings, job, skill)
        return

    update_job(db, job_id, waiting_since=None)
    if kind == "write":
        # Eligible Writers exist, so ask the Researcher to choose one.
        _add_task(db, job_id, "invite", job["researcher"], "accepted",
                  settings.task_seconds)
        return
    best = ranked[0]
    add_event(
        db, "agent_chosen", f"The network chose {best['name']} to {kind}",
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
            " AND state IN ('failed', 'expired', 'declined')", (job_id,))
    }
    job = find_job(db, job_id)
    blocked_owners = set()
    if kind in ("write", "check"):
        used.add(job["researcher"])
    if kind == "check":
        used.update(
            row["agent_id"] for row in db.execute(
                "SELECT agent_id FROM tasks WHERE job_id = ? AND kind != 'check'",
                (job_id,))
        )
        blocked_owners = {
            registry.find_agent(db, agent_id)["owner"]
            for agent_id in (job["researcher"], job["writer"])
        }
    views = [
        registry.public_view(agent, settings.online_seconds)
        for agent in registry.list_agents(db, skill)
        if agent["agent_id"] not in used and agent["owner"] not in blocked_owners
    ]
    eligible = [view for view in views if view["eligible"][skill]]
    if kind == "write" and _is_newcomer_turn(db, job):
        return [view for view in eligible if _is_newcomer(db, view)] or eligible
    return eligible


def _is_newcomer_turn(db, job: dict) -> bool:
    """Only the first Writer's place is reserved. If that Writer fails, declines or
    ignores the offer, the best Writer goes next."""
    dropped_out = db.execute(
        "SELECT 1 FROM tasks WHERE job_id = ? AND kind = 'write'"
        " AND state IN ('failed', 'expired', 'declined')", (job["job_id"],),
    ).fetchone()
    return bool(job["newcomer_turn"]) and not dropped_out


def _is_newcomer(db, agent: dict) -> bool:
    """True for a Writer that has never finished or failed a writing task."""
    finished = db.execute(
        "SELECT COUNT(*) FROM tasks WHERE agent_id = ? AND kind = 'write'"
        " AND state IN ('done', 'failed')", (agent["agent_id"],),
    ).fetchone()[0]
    return finished == 0 and agent["failures"]["write_quiz"] == 0


def _can_still_invite(db, settings: Settings, job: dict) -> bool:
    """False if the Researcher has gone away or failed to invite in time."""
    return job["researcher"] in [
        agent["agent_id"] for agent in _candidates(db, settings, job["job_id"], "research")
    ]


def _wait_or_fail(db, settings: Settings, job: dict, skill: str) -> None:
    now = int(time.time())
    if job["waiting_since"] is None:
        update_job(db, job["job_id"], waiting_since=now)
    elif now - job["waiting_since"] >= settings.no_agent_seconds:
        _fail_job(
            db, job, "no_eligible_agent",
            f"No eligible agent for {skill} appeared in {settings.no_agent_seconds} seconds",
        )


def _fail_job(db, job: dict, reason: str, why: str) -> None:
    update_job(db, job["job_id"], state="failed", reason=reason)
    add_event(db, "job_failed", f"The job failed: {job['title']}", why,
              actor="network", job_id=job["job_id"], data={"reason": reason})


def _expire_task(db, job_id: str) -> None:
    task = _open_task(db, job_id)
    if task is None or task["expires_at"] > time.time():
        return
    close_task(db, task, "expired")
    _free_place(db, task)
    answered = task["state"] == "accepted"
    add_event(
        db, "task_expired", f"{agent_name(db, task['agent_id'])} lost its {task['kind']} task",
        "It accepted the task but did not deliver in time" if answered
        else "It did not answer the offer in time",
        actor="network", subject=task["agent_id"], job_id=job_id,
        data={"task_id": task["task_id"], "was_accepted": answered},
    )
    if answered:
        trust.change(db, job_id, task["agent_id"], SKILL_FOR[task["kind"]],
                     MISSED_DEADLINE, "It accepted a task but did not deliver in time")


def _free_place(db, task: dict) -> None:
    """Put the job back to where it can look for a replacement."""
    if task["state"] != "accepted":
        return
    if task["kind"] == "research":
        update_job(db, task["job_id"], researcher=None)
    elif task["kind"] == "write":
        update_job(db, task["job_id"], state="inviting", writer=None)
    elif task["kind"] == "check":
        update_job(db, task["job_id"], checker=None)


# --- Stopping ---

def stop_all(db) -> int:
    """Stop every active job for good and return how many there were."""
    active = [job for job in list_jobs(db) if job["state"] in ACTIVE_STATES]
    for job in active:
        _cancel_task(db, _open_task(db, job["job_id"]), "The whole network was stopped")
        update_job(db, job["job_id"], state="stopped", reason="network_stopped")
        add_event(db, "job_stopped", f"The job was stopped: {job['title']}",
                  "The operator stopped everything", actor="network",
                  job_id=job["job_id"])
    return len(active)


def release_tasks_of(db, settings: Settings, agent_id: str) -> None:
    """Take back a paused agent's tasks and look for someone else."""
    rows = db.execute(
        "SELECT * FROM tasks WHERE agent_id = ? AND state IN ('offered', 'accepted')",
        (agent_id,),
    ).fetchall()
    for task in map(dict, rows):
        _cancel_task(db, task, "The agent was paused")
        _free_place(db, task)
        if task["kind"] == "write" and task["state"] == "accepted":
            # Being paused is not a failed attempt.
            db.execute("UPDATE jobs SET writer_attempts = writer_attempts - 1"
                       " WHERE job_id = ?", (task["job_id"],))
        advance(db, settings, task["job_id"])


def _cancel_task(db, task: dict | None, why: str) -> None:
    if task is None:
        return
    close_task(db, task, "cancelled")
    add_event(
        db, "task_cancelled",
        f"{agent_name(db, task['agent_id'])} lost its {task['kind']} task", why,
        actor="network", subject=task["agent_id"], job_id=task["job_id"],
        data={"task_id": task["task_id"]},
    )


def note_halted(db, message: dict) -> None:
    """Log the agent's own claim that it has stopped working on closed tasks."""
    body = message["body"]
    halted = body.get("halted", [])
    if (
        not set(body) <= {"halted"}
        or not isinstance(halted, list)
        or len(halted) > MOST_HALTED
        or not all(isinstance(task_id, str) for task_id in halted)
    ):
        raise ApiError("malformed", "halted must be a short list of task IDs")
    for task_id in halted:
        is_new = db.execute(
            "UPDATE tasks SET halted = 1 WHERE task_id = ? AND agent_id = ?"
            " AND halted = 0 AND state IN ('cancelled', 'expired')",
            (task_id, message["sender"]),
        ).rowcount
        if is_new:
            task = _find_task(db, task_id)
            add_event(
                db, "work_halted",
                f"{agent_name(db, message['sender'])} says it stopped working",
                "Its task was taken away", actor=message["sender"],
                job_id=task["job_id"], data={"task_id": task_id},
            )


# --- Tasks ---

def _offer(db, settings, job_id, kind, agent_id, invitation=None) -> None:
    task_id = _add_task(db, job_id, kind, agent_id, "offered",
                        settings.offer_seconds, invitation)
    add_event(
        db, "task_offered", f"{agent_name(db, agent_id)} was offered a {kind} task",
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
         _deadline(seconds), invitation),
    )
    return task_id


def _deadline(seconds: int) -> int:
    """Rounded up, so an agent always gets at least this many seconds."""
    return math.ceil(time.time()) + seconds


def _find_task(db, task_id) -> dict | None:
    row = db.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


def _open_task(db, job_id: str) -> dict | None:
    row = db.execute(
        "SELECT * FROM tasks WHERE job_id = ? AND state IN ('offered', 'accepted')",
        (job_id,),
    ).fetchone()
    return dict(row) if row else None


def own_task(db, message: dict, *other_fields: str) -> dict:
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


def require_open(task: dict, state: str) -> None:
    if task["state"] != state or task["expires_at"] <= time.time():
        raise ApiError("task_closed", f"The task is not open as {state} any more")


def close_task(db, task: dict, state: str, result_hash: str | None = None) -> None:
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
        details["newcomer_turn"] = _is_newcomer_turn(db, job)
    elif task["state"] == "accepted":
        details["chapter"] = job["chapter"]
        details["question_count"] = job["question_count"]
        if task["kind"] == "write":
            details["facts_message"] = json.loads(job["facts_message"])
        elif task["kind"] == "check":
            details["quiz_message"] = json.loads(job["quiz_message"])
    shown = ("task_id", "job_id", "attempt", "kind", "state", "expires_at")
    return {**{name: task[name] for name in shown}, "input": details}


# --- Small helpers ---

def read_text(body: dict, name: str) -> str:
    value = body[name]
    if not isinstance(value, str) or not value.strip() or len(value) > 500:
        raise ApiError("malformed", f"{name} must be text of 1 to 500 characters")
    return value


def update_job(db, job_id: str, **values) -> None:
    # The column names come from this file, never from a message.
    columns = ", ".join(f"{name} = ?" for name in values)
    db.execute(f"UPDATE jobs SET {columns} WHERE job_id = ?", (*values.values(), job_id))


def agent_name(db, agent_id: str) -> str:
    return registry.find_agent(db, agent_id)["name"]


def _summary(agents: list[dict], skill: str) -> list[dict]:
    return [
        {"agent_id": agent["agent_id"], "name": agent["name"],
         "trust": agent["trust"][skill], "failures": agent["failures"][skill],
         "active_jobs": agent["active_jobs"]}
        for agent in agents
    ]

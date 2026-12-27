"""Take part in real jobs, honestly or not, alongside the running agents."""

import time

from agents.mock import write_quiz
from attacks.common import AttackError, Identity, call, must_accept
from shared.envelope import read_message

QUESTION_COUNT = 2
JOB_SECONDS = 90
FINISHED = ("completed", "failed", "stopped")


def find_missing_skill(http) -> str | None:
    """Return a skill that no running agent can do, or None if all are there."""
    for skill in ("research", "write_quiz", "check_quiz"):
        agents = call(http, "GET", f"/agents?skill={skill}").data.get("agents", [])
        if not any(agent["eligible"][skill] for agent in agents):
            return skill
    return None


def need_honest_agents(http) -> None:
    skill = find_missing_skill(http)
    if skill:
        raise AttackError(f"no agent can do {skill}. Run scripts\\start.ps1 first")


def run_job(http, writer: Identity, make_quiz, operator_key: str, pause: float):
    """Run one job. If this Writer is invited, it hands in
    make_quiz(chapter, facts, question_count). Return the job and its events."""
    def take_turn(job_id: str) -> None:
        for task in open_tasks(http, writer, job_id):
            if task["state"] == "offered":
                hand_in_quiz(http, writer, task, make_quiz)

    return finish_job(http, take_turn, operator_key, pause)


def open_tasks(http, agent: Identity, job_id: str) -> list[dict]:
    """Ask for this agent's tasks. Asking also keeps the agent online."""
    tasks = must_accept(http, agent.message("poll", {}), "polling").data["tasks"]
    return [task for task in tasks if task["job_id"] == job_id]


def finish_job(http, take_turn, operator_key: str, pause: float):
    """Create a job and call take_turn(job_id) until the job has ended."""
    reply = call(http, "POST", "/jobs", headers={"X-Operator-Key": operator_key},
                 json={"title": "Village quiz", "question_count": QUESTION_COUNT})
    if reply.status != 201:
        raise AttackError(f"creating a job failed: {reply}")
    job_id = reply.data["job_id"]

    deadline = time.monotonic() + JOB_SECONDS
    while time.monotonic() < deadline:
        take_turn(job_id)
        job = call(http, "GET", f"/jobs/{job_id}").data
        if job["state"] in FINISHED:
            events = call(http, "GET", f"/events?limit=500&job_id={job_id}").data["events"]
            return job, events
        time.sleep(pause)
    raise AttackError(f"job {job_id} was not finished after {JOB_SECONDS} seconds")


def hand_in_quiz(http, writer: Identity, offer: dict, make_quiz) -> None:
    task_id, job_id = offer["task_id"], offer["job_id"]
    accepted = must_accept(
        http, writer.message("accept", {"task_id": task_id}, job_id), "accepting the task"
    )
    given = accepted.data["task"]["input"]
    facts = read_message(given["facts_message"])["body"]["result"]["facts"]
    must_accept(http, writer.message("submit", {
        "task_id": task_id, "mode": "mock",
        "result": make_quiz(given["chapter"], facts, given["question_count"]),
        "why": "Every answer comes straight from the chapter",
    }, job_id), "handing in the quiz")


def earn_trust(http, writer: Identity, operator_key: str, pause: float) -> dict:
    """Finish one honest job as this Writer and return the job."""
    for _ in range(3):  # Another Writer may win a job, such as a newcomer's turn.
        job, _ = run_job(http, writer, write_quiz, operator_key, pause)
        if job["state"] == "completed" and job["writer"] == writer.agent_id:
            return job
    raise AttackError(f"{writer.name} could not finish an honest job first")

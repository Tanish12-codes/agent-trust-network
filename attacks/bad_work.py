"""Bad work: a trusted Writer goes bad and hands in wrong quizzes.

Run it while the network and its agents are running:  python -m attacks.bad_work
The plan and its limits are in docs/attack-bad-work.md.
"""

import re
import sys
import time

from attacks.common import (
    Attempt,
    AttackError,
    Identity,
    Report,
    approve,
    call,
    must_accept,
    read_agent,
    run_from_command_line,
    show_trust,
)
from shared.envelope import read_message

QUESTION_COUNT = 2
MAX_JOBS = 10
JOB_SECONDS = 90
FINISHED = ("completed", "failed", "stopped")


# --- The bad quizzes ---

def made_up_quiz(facts: list[dict]) -> dict:
    """Wrong answers, with evidence that is not in the chapter."""
    return {"questions": [
        {
            "question": f"What is treasure number {number} of the village?",
            "options": ["a golden castle", "a silver ship", "a glass tower", "a red moon"],
            "answer": "a golden castle",
            "source_quote": f"Treasure number {number} of the village is a golden castle.",
        }
        for number in range(1, QUESTION_COUNT + 1)
    ]}


def misleading_quiz(facts: list[dict]) -> dict:
    """Wrong answers with real evidence: each quote is a whole sentence of the
    chapter, but it belongs to a different question."""
    quotes = [fact["source_quote"] for fact in facts]
    questions = []
    for number in range(QUESTION_COUNT):
        asked, quoted = quotes[number], quotes[(number + QUESTION_COUNT) % len(quotes)]
        truth, wrong = _longest_word(asked), _longest_word(quoted)
        questions.append({
            "question": "Fill the gap: " + asked.replace(truth, "____"),
            "options": [wrong, truth, "lantern", "marble"],
            "answer": wrong,
            "source_quote": quoted,
        })
    return {"questions": questions}


def _longest_word(text: str) -> str:
    return max(re.findall(r"\w+", text), key=len)


# --- The attack ---

def attack(http, operator_key: str | None = None, pause: float = 0.3) -> Report:
    if not operator_key:
        raise AttackError("set ATN_OPERATOR_KEY, because this attack needs new jobs")
    _need_honest_agents(http)

    report = Report("BAD WORK")
    rival = Identity("Rival-Writer", "rival-owner")
    must_accept(http, rival.register_message(), "registering the rival")
    approve(http, rival.agent_id, "write_quiz", operator_key)
    before = read_agent(http, rival.agent_id)

    # The quiet cheat goes first, while the rival is still trusted. After that
    # it hands in made-up work until the network stops choosing it.
    cheats = [("Handed in wrong answers with real quotes that do not answer the"
               " question", misleading_quiz)]
    cheats += [("Handed in wrong answers with made-up quotes", made_up_quiz)] * (MAX_JOBS - 1)
    for number, (tried, make_quiz) in enumerate(cheats, 1):
        print(f"Job {number}: waiting for the agents...", file=sys.stderr, flush=True)
        job, events = _run_job(http, rival, make_quiz, operator_key, pause)
        choice = _first_writer_choice(events)
        if choice["subject"] != rival.agent_id:
            report.attempts.append(Attempt(
                "Waited to be invited again",
                f"{choice['what']}. {choice['why']}", got_through=False,
            ))
            report.notes.append(f"the network stopped choosing the rival after {number - 1} jobs")
            break
        report.attempts.append(_judge(tried, job, events, rival))
    else:
        report.notes.append(f"the rival was still being chosen after {MAX_JOBS} jobs")

    after = read_agent(http, rival.agent_id)
    changes = [entry["trust_after"] for entry in after["trust_history"]]
    report.reputation = [
        f"Rival {rival.agent_id}: {show_trust(before)} -> {show_trust(after)}",
        "Its trust after each change: " + ", ".join(map(str, changes)),
    ]
    report.notes.append("the operator approved the rival first, so it had trust to lose")
    return report


def _need_honest_agents(http) -> None:
    for skill in ("research", "write_quiz", "check_quiz"):
        agents = call(http, "GET", f"/agents?skill={skill}").data.get("agents", [])
        if not any(agent["eligible"][skill] for agent in agents):
            raise AttackError(f"no agent can do {skill}. Run scripts\\start.ps1 first")


def _run_job(http, rival: Identity, make_quiz, operator_key: str, pause: float):
    """Run one job in which the rival cheats if it is invited."""
    reply = call(http, "POST", "/jobs", headers={"X-Operator-Key": operator_key},
                 json={"title": "Quiz with a bad writer", "question_count": QUESTION_COUNT})
    if reply.status != 201:
        raise AttackError(f"creating a job failed: {reply}")
    job_id = reply.data["job_id"]

    deadline = time.monotonic() + JOB_SECONDS
    while time.monotonic() < deadline:
        for task in must_accept(http, rival.message("poll", {}), "polling").data["tasks"]:
            if task["job_id"] == job_id and task["state"] == "offered":
                _hand_in(http, rival, task, make_quiz)
        job = call(http, "GET", f"/jobs/{job_id}").data
        if job["state"] in FINISHED:
            events = call(http, "GET", f"/events?limit=500&job_id={job_id}").data["events"]
            return job, events
        time.sleep(pause)
    raise AttackError(f"job {job_id} was not finished after {JOB_SECONDS} seconds")


def _hand_in(http, rival: Identity, offer: dict, make_quiz) -> None:
    task_id, job_id = offer["task_id"], offer["job_id"]
    accepted = must_accept(
        http, rival.message("accept", {"task_id": task_id}, job_id), "accepting the task"
    )
    facts = read_message(accepted.data["task"]["input"]["facts_message"])
    must_accept(http, rival.message("submit", {
        "task_id": task_id, "result": make_quiz(facts["body"]["result"]["facts"]),
        "mode": "mock", "why": "Every answer comes straight from the chapter",
    }, job_id), "handing in the quiz")


def _first_writer_choice(events: list[dict]) -> dict:
    for event in events:
        if event["type"] == "agent_chosen" and event["data"]["skill"] == "write_quiz":
            return event
    raise AttackError("no Writer was chosen, so the attack was not tested")


def _judge(tried: str, job: dict, events: list[dict], rival: Identity) -> Attempt:
    """Report what the log says. It worked if the rival's quiz was published."""
    kinds = ("quiz_verified", "concern_raised", "trust_changed")
    about_rival = [
        f"{event['what']} ({event['why']})" for event in events
        if event["type"] in kinds and event["subject"] == rival.agent_id
    ]
    if not about_rival:
        raise AttackError("the bad quiz was never checked, so the attack was not tested")
    published = job["state"] == "completed" and job["writer"] == rival.agent_id
    if published:
        ending = "The bad quiz was PUBLISHED"
    elif job["state"] == "completed":
        ending = f"The bad quiz was dropped, and {job['writer']} finished the job"
    else:
        ending = f"The bad quiz was dropped, and the job {job['state']}: {job['reason']}"
    return Attempt(tried, ". ".join([*about_rival, ending]), got_through=published)


if __name__ == "__main__":
    run_from_command_line(attack)

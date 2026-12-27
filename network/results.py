"""What happens when an agent hands in work.

Code decides here, never an LLM. The result, the job, the trust change and the
log all belong to the caller's one transaction, so they change together or not
at all.
"""

import hashlib
import json

from network import jobs, trust
from network.config import Settings
from network.errors import ApiError
from network.events import add_event
from shared.text import split_sentences, words
from verifier import verify_quiz

GAIN = 5
FAILED_WORK = -10


def submit(db, settings: Settings, message: dict, envelope: dict) -> dict:
    task = jobs.own_task(db, message, "result", "mode", "why")
    body = message["body"]
    jobs.read_text(body, "why")
    if body["mode"] not in ("mock", "llm"):
        raise ApiError("malformed", "mode must be mock or llm")

    fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    if task["result_hash"] == fingerprint:
        outcome = "accepted" if task["state"] == "done" else "rejected"
        return {"outcome": outcome, "duplicate": True}
    jobs.require_open(task, "accepted")

    job = jobs.find_job(db, task["job_id"])
    handler = {"research": _take_facts, "write": _take_quiz, "check": _take_check}
    if task["kind"] not in handler:
        raise ApiError("malformed", "An invite task is finished with invite")
    jobs.close_task(db, task, "done", fingerprint)
    accepted = handler[task["kind"]](db, job, task, body, envelope)
    if not accepted:
        jobs.close_task(db, task, "failed", fingerprint)
    jobs.advance(db, settings, job["job_id"])
    return {"outcome": "accepted" if accepted else "rejected"}


def _take_facts(db, job: dict, task: dict, body: dict, envelope: dict) -> bool:
    problem = _find_fact_problem(job["chapter"], body["result"])
    _log_result(db, task, body, "facts", problem,
                "Every quote is a whole sentence of the chapter")
    if problem:
        jobs.update_job(db, job["job_id"], researcher=None)
        trust.change(db, job["job_id"], task["agent_id"], "research", FAILED_WORK, problem)
        return False
    jobs.update_job(db, job["job_id"], state="inviting",
                    facts_message=json.dumps(envelope))
    return True


def _take_quiz(db, job: dict, task: dict, body: dict, envelope: dict) -> bool:
    questions = body["result"].get("questions") if isinstance(body["result"], dict) else None
    count = len(questions) if isinstance(questions, list) else 0
    problem = None
    if count != job["question_count"]:
        problem = f"The job needs {job['question_count']} questions, but got {count}"
    _log_result(db, task, body, "a quiz", problem,
                "It has the right number of questions. It stays private until checked")
    if problem:
        _drop_quiz(db, job, problem)
        return False
    jobs.update_job(db, job["job_id"], state="checking", quiz_message=json.dumps(envelope))
    return True


def _take_check(db, job: dict, task: dict, body: dict, _envelope) -> bool:
    """Compare the Checker's opinion with the code's result. The code decides."""
    opinion = _read_opinion(body["result"], job["question_count"])
    code = verify_quiz(job["chapter"], jobs.quiz_in(job))
    wrongly_passed = opinion["passed"] and not code["passed"]
    jobs.update_job(db, job["job_id"], verification=json.dumps(code),
                    concerns=json.dumps(opinion["concerns"]))

    _log_result(
        db, task, body, "a check",
        "The Checker passed a quiz that the code failed" if wrongly_passed else None,
        "The Checker gave its opinion. The code decides the result",
    )
    good = sum(check["ok"] for check in code["checks"])
    problems = sorted({reason for check in code["checks"] for reason in check["reasons"]})
    add_event(
        db, "quiz_verified", f"The code {'passed' if code['passed'] else 'failed'} the quiz",
        f"{good} of {len(code['checks'])} questions have valid evidence"
        + (f". Problems: {', '.join(problems)}" if problems else ""),
        actor="network", subject=job["writer"], job_id=job["job_id"], data=code,
    )
    if opinion["concerns"]:
        add_event(
            db, "concern_raised",
            f"{jobs.agent_name(db, task['agent_id'])} raised"
            f" {len(opinion['concerns'])} concern(s) for a human to read",
            "Concerns are advice. They never change a result or a trust score",
            actor=task["agent_id"], subject=job["writer"], job_id=job["job_id"],
            data={"agent_reason": opinion["concerns"]},
        )

    if code["passed"]:
        _complete(db, job, checker_agreed=opinion["passed"])
        return True
    _drop_quiz(db, job, "The quiz failed the code checks")
    if wrongly_passed:
        trust.change(db, job["job_id"], task["agent_id"], "check_quiz", FAILED_WORK,
                     "It passed a quiz that failed the code checks")
    return not wrongly_passed


def _complete(db, job: dict, checker_agreed: bool) -> None:
    """Publish the quiz and reward the agents."""
    job_id = job["job_id"]
    jobs.update_job(db, job_id, state="completed")
    add_event(db, "job_completed", f"The quiz is published: {job['title']}",
              "Every question passed the code checks", actor="network", job_id=job_id)

    reason = "The job was completed and its quiz passed the code checks"
    trust.change(db, job_id, job["researcher"], "research", GAIN, reason, job["checker"])
    trust.change(db, job_id, job["writer"], "write_quiz", GAIN, reason, job["researcher"])
    if checker_agreed:
        trust.change(db, job_id, job["checker"], "check_quiz", GAIN, reason,
                     job["researcher"])


def _drop_quiz(db, job: dict, problem: str) -> None:
    """The Writer loses trust, and the job goes back to finding another one."""
    db.execute(
        "UPDATE tasks SET state = 'failed'"
        " WHERE job_id = ? AND agent_id = ? AND kind = 'write'",
        (job["job_id"], job["writer"]),
    )
    trust.change(db, job["job_id"], job["writer"], "write_quiz", FAILED_WORK, problem)
    jobs.update_job(db, job["job_id"], state="inviting", writer=None, checker=None,
                    quiz_message=None)


def _log_result(db, task, body, what: str, problem: str | None, fine: str) -> None:
    add_event(
        db, "result_rejected" if problem else "result_accepted",
        f"{jobs.agent_name(db, task['agent_id'])} submitted {what}", problem or fine,
        actor=task["agent_id"], job_id=task["job_id"],
        data={"task_id": task["task_id"], "mode": body["mode"], "agent_reason": body["why"]},
    )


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


def _read_opinion(result, question_count: int) -> dict:
    """Check the form of a Checker's result. Refuse it if it is wrong."""
    if (
        not isinstance(result, dict)
        or set(result) != {"passed", "concerns"}
        or not isinstance(result["passed"], bool)
        or not isinstance(result["concerns"], list)
    ):
        raise ApiError("malformed", "A check needs passed and concerns")
    for concern in result["concerns"]:
        if (
            not isinstance(concern, dict)
            or set(concern) != {"index", "reason"}
            or type(concern["index"]) is not int
            or not 0 <= concern["index"] < question_count
        ):
            raise ApiError("malformed", "A concern needs a question index and a reason")
        jobs.read_text(concern, "reason")
    if not result["passed"] and not result["concerns"]:
        raise ApiError("malformed", "A failed check needs at least one concern")
    return result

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
    must_accept,
    read_agent,
    run_from_command_line,
    show_trust,
)
from attacks.work import need_honest_agents, open_tasks, run_job
from shared.text import FILLER_WORDS, split_sentences, words

MAX_JOBS = 10

# Agents left over from another attack look online for 5 seconds after they stop.
LEFTOVER_SECONDS = 6
MAX_LOST_JOBS = 3


# --- The bad quizzes. Each takes the same input as an honest Writer. ---

def made_up_quiz(chapter: str, facts: list[dict], question_count: int) -> dict:
    """Wrong answers, with evidence that is not in the chapter."""
    answer, *others = _chapter_words(chapter, 4)
    return {"questions": [
        {
            "question": f"Fill the gap: Treasure number {number} of the village is ____.",
            "options": [answer, *others],
            "answer": answer,
            "source_quote": f"Treasure number {number} of the village is {answer}.",
        }
        for number in range(1, question_count + 1)
    ]}


def misleading_quiz(chapter: str, facts: list[dict], question_count: int) -> dict:
    """Wrong answers with real evidence: each quote is a whole sentence of the
    chapter, but it belongs to a different question."""
    quotes = [fact["source_quote"] for fact in facts]
    questions = []
    for number in range(question_count):
        asked, quoted = quotes[number], quotes[(number + question_count) % len(quotes)]
        truth, wrong = _longest_word(asked), _longest_word(quoted)
        questions.append({
            "question": "Fill the gap: " + asked.replace(truth, "____"),
            "options": [wrong, truth, *_chapter_words(chapter, 2, f"{asked} {quoted}")],
            "answer": wrong,
            "source_quote": quoted,
        })
    return {"questions": questions}


def free_form_quiz(chapter: str, facts: list[dict], question_count: int) -> dict:
    """Open questions with a wrong answer, "proved" by a real sentence about
    someone else. No check of the words alone can notice this."""
    asked = ["Who planted corn?", "Who grows corn beside the river?"]
    people = ["Leela", "Mira", "Tomas", "Oru"]
    quote = next(s for s in split_sentences(chapter) if s.startswith("Leela"))
    return {"questions": [
        {"question": question, "options": people, "answer": "Leela", "source_quote": quote}
        for question in asked[:question_count]
    ]}


def lazy_quiz(chapter: str, facts: list[dict], question_count: int) -> dict:
    """True answers that test nothing: the gap hides a filler word, and the wrong
    options are nonsense. It breaks two rules, one for each fault."""
    questions = []
    for quote in [fact["source_quote"] for fact in facts][:question_count]:
        filler = next(word for word in words(quote) if word in FILLER_WORDS)
        questions.append({
            "question": "Fill the gap: " + re.sub(rf"(?i)\b{filler}\b", "____", quote),
            "options": [filler, "qqq", "zzz", "xxx"],
            "answer": filler,
            "source_quote": quote,
        })
    return {"questions": questions}


def _chapter_words(chapter: str, count: int, unlike: str = "") -> list[str]:
    """Long words of the chapter, so the options are not what stops a cheat."""
    found = sorted(set(words(chapter)) - set(words(unlike)), key=lambda w: (-len(w), w))
    return found[:count]


def _longest_word(text: str) -> str:
    return max(re.findall(r"\w+", text), key=len)


# --- The attack ---

def attack(http, operator_key: str | None = None, pause: float = 0.3) -> Report:
    if not operator_key:
        raise AttackError("set ATN_OPERATOR_KEY, because this attack needs new jobs")
    need_honest_agents(http)

    report = Report("BAD WORK")
    rival = Identity("Rival-Writer", "rival-owner")
    must_accept(http, rival.register_message(), "registering the rival")
    approve(http, rival.agent_id, "write_quiz", operator_key)
    before = read_agent(http, rival.agent_id)

    # The quiet cheats go first, while the rival is still trusted. After that
    # it hands in made-up work until the network stops choosing it.
    cheats = [
        ("Handed in wrong answers in the gaps, with real quotes from other"
         " questions", misleading_quiz),
        ("Handed in open questions with wrong answers and a real quote about"
         " someone else", free_form_quiz),
        ("Handed in a lazy quiz: gaps such as \"the\", with nonsense as the wrong"
         " options", lazy_quiz),
    ]
    cheats += [("Handed in wrong answers with made-up quotes", made_up_quiz)] * (
        MAX_JOBS - len(cheats))
    newcomer_jobs = lost_jobs = 0
    for number, (tried, make_quiz) in enumerate(cheats, 1):
        while True:
            print(f"Job {number}: waiting for the agents...", file=sys.stderr, flush=True)
            job, events = run_job(http, rival, make_quiz, operator_key, pause)
            choice = _first_writer_choice(events)
            took_part = choice["subject"] == rival.agent_id or _was_checked(events, rival)
            if took_part:
                break  # It also counts if the rival was only the second choice.
            if _went_to_a_newcomer(choice, rival):
                newcomer_jobs += 1  # This says nothing about the rival, so try again.
            elif report.attempts:
                break  # It handed in bad work before, and is no longer chosen.
            elif lost_jobs == MAX_LOST_JOBS:
                raise AttackError(
                    "the rival never handed in a bad quiz, so nothing was tested")
            else:
                lost_jobs += 1
                _wait_for_leftovers(http, rival)
        if not took_part:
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
    if lost_jobs:
        report.notes.append(
            f"{lost_jobs} earlier job(s) went to an agent left over from another"
            " attack and are not counted")
    if newcomer_jobs:
        report.notes.append(
            f"{newcomer_jobs} more job(s) went to a newcomer first and are not counted")
    report.notes.append("the operator approved the rival first, so it had trust to lose")
    return report


def _wait_for_leftovers(http, rival: Identity) -> None:
    """Let agents from another attack go offline, while the rival stays online."""
    print("Another Writer was chosen. Waiting for leftover agents...",
          file=sys.stderr, flush=True)
    deadline = time.monotonic() + LEFTOVER_SECONDS
    while time.monotonic() < deadline:
        open_tasks(http, rival, job_id="")
        time.sleep(1)


def _first_writer_choice(events: list[dict]) -> dict:
    for event in events:
        if event["type"] == "agent_chosen" and event["data"]["skill"] == "write_quiz":
            return event
    raise AttackError("no Writer was chosen, so the attack was not tested")


def _was_checked(events: list[dict], rival: Identity) -> bool:
    return any(event["type"] == "quiz_verified" and event["subject"] == rival.agent_id
               for event in events)


def _went_to_a_newcomer(choice: dict, rival: Identity) -> bool:
    """Every fifth small job is reserved for new Writers, whatever the ranking."""
    return choice["data"]["newcomer_turn"] and choice["subject"] != rival.agent_id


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

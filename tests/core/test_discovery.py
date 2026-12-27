"""Finding a partner: ranking, invitations and what happens when they fail."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from network import jobs
from network.database import transaction
from shared.envelope import read_message, signature_ok
from shared.ranking import explain, rank

QUOTE = "Tomas grows corn beside the river."
FACTS = {"result": {"facts": [{"fact": QUOTE, "source_quote": QUOTE}]},
         "mode": "mock", "why": "Read the chapter"}


def code(reply):
    return reply.json()["error"]["code"]


def do_research(researcher):
    """Take the offered research task and return the invite task that follows."""
    [task] = researcher.tasks()
    assert researcher.answer("accept", task).status_code == 200
    assert researcher.answer("submit", task, **FACTS).json()["outcome"] == "accepted"
    [task] = researcher.tasks()
    assert task["kind"] == "invite"
    return task


def invite(researcher, task, writer):
    return researcher.answer("invite", task, recipient=writer.agent_id, reason="Best")


def candidate(name, trust=0, failures=0, active_jobs=0):
    return {"agent_id": name, "trust": {"write_quiz": trust},
            "failures": {"write_quiz": failures}, "active_jobs": active_jobs}


@pytest.mark.parametrize("best, other, reason", [
    (candidate("a", trust=5), candidate("b"), "highest trust"),
    (candidate("a", trust=5, failures=3), candidate("b"), "highest trust"),
    (candidate("a"), candidate("b", failures=1), "fewer failures"),
    (candidate("a"), candidate("b", active_jobs=1), "fewer active jobs"),
])
def test_ranking_and_its_reason(best, other, reason):
    for agents in ([best, other], [other, best]):
        ranked = rank(agents, "write_quiz", "job_1")
        assert ranked[0] is best
        assert reason in explain(ranked, "write_quiz", "job_1")


def test_full_ties_are_repeatable_but_differ_between_jobs():
    agents = [candidate("a"), candidate("b")]
    winners = [rank(agents, "write_quiz", f"job_{n}")[0]["agent_id"] for n in range(50)]
    again = [rank(agents, "write_quiz", f"job_{n}")[0]["agent_id"] for n in range(50)]
    assert winners == again
    assert set(winners) == {"a", "b"}


def test_researcher_finds_and_invites_one_of_two_writers(http, join, new_job):
    researcher = join("Researcher-1", "research")
    writers = {w.agent_id: w for w in (join("Writer-1"), join("Writer-2"))}
    job_id = new_job().json()["job_id"]
    task = do_research(researcher)

    found = task["input"]["candidates"]
    assert {agent["agent_id"] for agent in found} == set(writers)
    chosen = writers[rank(found, "write_quiz", job_id)[0]["agent_id"]]
    assert invite(researcher, task, chosen).json()["followed_rule"] is True

    [offer] = chosen.tasks()
    assert set(offer["input"]) == {"invitation"}
    assert signature_ok(offer["input"]["invitation"], researcher.public_key)
    assert read_message(offer["input"]["invitation"])["recipient"] == chosen.agent_id
    accepted = chosen.answer("accept", offer).json()["task"]
    assert signature_ok(accepted["input"]["facts_message"], researcher.public_key)

    job = http.get(f"/jobs/{job_id}").json()
    assert (job["state"], job["writer"]) == ("writing", chosen.agent_id)
    events = http.get("/events", params={"job_id": job_id}).json()["events"]
    choice = [e for e in events if e["type"] == "agent_chosen"][-1]
    assert choice["actor"] == researcher.agent_id
    assert len(choice["data"]["candidates"]) == 2
    assert all(event["what"] and event["why"] for event in events)


def test_ignoring_the_ranking_is_allowed_but_logged(http, join, new_job):
    researcher = join("Researcher-1", "research")
    writers = {w.agent_id: w for w in (join("Writer-1"), join("Writer-2"))}
    job_id = new_job().json()["job_id"]
    task = do_research(researcher)
    worst = rank(task["input"]["candidates"], "write_quiz", job_id)[-1]
    reply = invite(researcher, task, writers[worst["agent_id"]])
    assert reply.json()["followed_rule"] is False


def test_if_a_writer_declines_the_other_one_is_invited(http, join, new_job):
    researcher = join("Researcher-1", "research")
    first, second = join("Writer-1"), join("Writer-2")
    new_job()
    invite(researcher, do_research(researcher), first)
    [offer] = first.tasks()
    assert first.answer("decline", offer, reason="Busy").status_code == 200
    [task] = researcher.tasks()
    assert [a["agent_id"] for a in task["input"]["candidates"]] == [second.agent_id]
    assert code(invite(researcher, task, first)) == "agent_not_eligible"


def expire_open_task(settings):
    """Move the open task's deadline into the past, then run the job timer."""
    with transaction(settings.database) as db:
        db.execute("UPDATE tasks SET expires_at = 1"
                   " WHERE state IN ('offered', 'accepted')")
    jobs.tick(settings)


def test_a_silent_writer_is_replaced_and_its_late_answer_refused(
    settings, join, new_job
):
    researcher = join("Researcher-1", "research")
    first, second = join("Writer-1"), join("Writer-2")
    new_job()
    invite(researcher, do_research(researcher), first)
    [offer] = first.tasks()
    first.answer("accept", offer)
    expire_open_task(settings)
    assert code(first.answer("submit", offer, **FACTS)) == "task_closed"
    [task] = researcher.tasks()
    assert [a["agent_id"] for a in task["input"]["candidates"]] == [second.agent_id]


def test_untrusted_researcher_gets_no_work_until_approved(http, join, new_job):
    researcher = join("Researcher-1", "research", approved=False)
    join("Writer-1")
    new_job()
    assert researcher.tasks() == []


def test_job_fails_if_no_agent_can_do_it(http, settings, new_job):
    job_id = new_job().json()["job_id"]
    with transaction(settings.database) as db:
        db.execute("UPDATE jobs SET waiting_since = 1")
    jobs.tick(settings)
    job = http.get(f"/jobs/{job_id}").json()
    assert (job["state"], job["reason"]) == ("failed", "no_eligible_agent")


def test_facts_without_real_evidence_are_rejected(http, join, new_job):
    researcher = join("Researcher-1", "research")
    join("Writer-1")
    job_id = new_job().json()["job_id"]
    [task] = researcher.tasks()
    researcher.answer("accept", task)
    fake = {"facts": [{"fact": "Corn is blue", "source_quote": "Corn is blue."}]}
    reply = researcher.answer("submit", task, **{**FACTS, "result": fake})
    assert reply.json()["outcome"] == "rejected"
    assert http.get(f"/jobs/{job_id}").json()["state"] == "researching"
    assert researcher.tasks() == []


def test_only_the_assigned_agent_can_act_on_a_task(join, new_job):
    researcher, writer = join("Researcher-1", "research"), join("Writer-1")
    new_job()
    [task] = researcher.tasks()
    assert code(writer.answer("accept", task)) == "not_your_task"


def test_a_result_counts_once_even_if_sent_many_times(http, join, new_job):
    researcher = join("Researcher-1", "research")
    join("Writer-1")
    job_id = new_job().json()["job_id"]
    [task] = researcher.tasks()
    researcher.answer("accept", task)
    with ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(
            lambda _: researcher.answer("submit", task, **FACTS).json(), range(6)))
    assert [reply.get("duplicate", False) for reply in replies].count(False) == 1
    different = {**FACTS, "why": "Changed my mind"}
    assert code(researcher.answer("submit", task, **different)) == "task_closed"
    events = http.get("/events", params={"job_id": job_id}).json()["events"]
    assert [event["type"] for event in events].count("result_accepted") == 1


def test_database_refuses_two_open_tasks_for_one_job(settings, join, new_job):
    join("Researcher-1", "research")
    new_job()
    with pytest.raises(sqlite3.IntegrityError), transaction(settings.database) as db:
        db.execute("INSERT INTO tasks (task_id, job_id, agent_id, kind, state, attempt,"
                   " expires_at) SELECT 'copy', job_id, agent_id, kind, state, 2,"
                   " expires_at FROM tasks")


def test_operator_actions_need_the_key(http, writer):
    job = {"title": "Quiz", "question_count": 2}
    approval = {"skill": "write_quiz", "reason": "Because"}
    for headers in ({}, {"X-Operator-Key": "wrong"}):
        assert code(http.post("/jobs", json=job, headers=headers)) == "bad_operator_key"
        page = f"/agents/{writer.agent_id}/approve"
        assert code(http.post(page, json=approval, headers=headers)) == "bad_operator_key"


def test_approving_twice_cannot_restore_lost_trust(http, settings, join):
    checker = join("Checker-1", "check_quiz")
    with transaction(settings.database) as db:
        db.execute("UPDATE skill_trust SET score = 20")
    http.post(f"/agents/{checker.agent_id}/approve",
              headers={"X-Operator-Key": "test-operator-key"},
              json={"skill": "check_quiz", "reason": "Again"})
    page = http.get(f"/agents/{checker.agent_id}").json()
    assert page["trust"] == {"check_quiz": 20}
    assert [entry["change"] for entry in page["trust_history"]] == [50]


@pytest.mark.parametrize("changes", [
    {"question_count": 0}, {"question_count": 11}, {"question_count": "2"},
    {"title": " "}, {"chapter": "..."}, {"extra": 1},
])
def test_bad_jobs_are_refused(new_job, changes):
    assert code(new_job(**changes)) == "malformed"

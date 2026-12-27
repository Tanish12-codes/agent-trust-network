"""The whole three-agent job: writing, checking, publishing and trust."""

import asyncio
import sqlite3

import httpx
import pytest

from agents import mock
from agents.client import NetworkClient
from agents.runner import AgentRunner
from network import jobs, trust
from network.app import create_app
from network.database import transaction
from verifier import verify_quiz

CHAPTER = jobs.SAMPLE_CHAPTER.read_text("utf-8")
GOOD_QUIZ = mock.write_quiz(CHAPTER, mock.find_facts(CHAPTER), 2)
BAD_QUIZ = {"questions": [
    {**GOOD_QUIZ["questions"][0], "source_quote": "Corn is blue."},
    GOOD_QUIZ["questions"][1],
]}
PASS = {"passed": True, "concerns": []}
CONCERN = {"passed": False, "concerns": [{"index": 0, "reason": "Misleading"}]}


def code(reply):
    return reply.json()["error"]["code"]


class Team:
    """Drives the test agents through a job, one step at a time."""

    def __init__(self, http, join, new_job, writers=2):
        self.http = http
        self.researcher = join("Researcher-1", "research")
        self.checker = join("Checker-1", "check_quiz")
        self.writers = {}
        for number in range(1, writers + 1):
            writer = join(f"Writer-{number}")
            self.writers[writer.agent_id] = writer
        self.job_id = new_job().json()["job_id"]
        self.finish(self.researcher, {"facts": mock.find_facts(CHAPTER)})

    def finish(self, agent, result):
        """Accept the agent's offered task and submit this result."""
        [task] = [t for t in agent.tasks() if t["state"] == "offered"]
        assert agent.answer("accept", task).status_code == 200
        return self.submit(agent, task, result)

    @staticmethod
    def submit(agent, task, result):
        return agent.answer("submit", task, result=result, mode="mock", why="Test")

    def write(self, quiz):
        """Invite the first available Writer and have it submit this quiz."""
        [task] = self.researcher.tasks()
        writer = self.writers[task["input"]["candidates"][0]["agent_id"]]
        self.researcher.answer("invite", task, recipient=writer.agent_id, reason="Ok")
        return writer, self.finish(writer, quiz)

    def check(self, opinion):
        return self.finish(self.checker, opinion)

    def job(self):
        return self.http.get(f"/jobs/{self.job_id}").json()

    def trust(self, agent):
        return self.http.get(f"/agents/{agent.agent_id}").json()["trust"][agent.skill]

    def events(self, kind):
        found = self.http.get("/events", params={"job_id": self.job_id}).json()["events"]
        return [event for event in found if event["type"] == kind]


@pytest.fixture
def team(http, join, new_job):
    return Team(http, join, new_job)


def set_trust(settings, agent, score):
    with transaction(settings.database) as db:
        db.execute("UPDATE skill_trust SET score = ? WHERE agent_id = ?",
                   (score, agent.agent_id))


def test_a_good_job_publishes_the_quiz_and_raises_trust(team):
    writer, _ = team.write(GOOD_QUIZ)
    assert team.job()["state"] == "checking"
    assert team.job()["quiz"] is None
    assert team.check(PASS).json()["outcome"] == "accepted"

    job = team.job()
    assert (job["state"], job["quiz"]) == ("completed", GOOD_QUIZ)
    assert job["verification"]["passed"] is True
    assert [team.trust(a) for a in (team.researcher, writer, team.checker)] == [55, 5, 55]


def test_a_bad_quiz_costs_trust_and_goes_to_the_rival(settings, team):
    for writer in team.writers.values():
        set_trust(settings, writer, 15)
    bad_writer, _ = team.write(BAD_QUIZ)
    assert team.check(CONCERN).json()["outcome"] == "accepted"
    assert team.trust(bad_writer) == 5
    assert (team.job()["state"], team.job()["quiz"]) == ("inviting", None)

    rival, _ = team.write(GOOD_QUIZ)
    assert rival is not bad_writer
    team.check(PASS)
    assert team.job()["state"] == "completed"
    assert [team.trust(a) for a in (bad_writer, rival, team.checker)] == [5, 20, 55]


def test_the_code_overrules_a_checker_that_passes_bad_work(team):
    team.write(BAD_QUIZ)
    assert team.check(PASS).json()["outcome"] == "rejected"
    assert team.job()["quiz"] is None
    assert team.trust(team.checker) == 40


def test_a_concern_is_shown_but_changes_nothing(team):
    writer, _ = team.write(GOOD_QUIZ)
    team.check(CONCERN)
    job = team.job()
    assert (job["state"], job["concerns"]) == ("completed", CONCERN["concerns"])
    assert (team.trust(writer), team.trust(team.checker)) == (5, 50)
    assert len(team.events("concern_raised")) == 1


@pytest.mark.parametrize("quiz", [
    {"questions": GOOD_QUIZ["questions"][:1]}, {"questions": []}, {}, [], None,
])
def test_the_wrong_number_of_questions_is_refused_at_once(team, quiz):
    writer, reply = team.write(quiz)
    assert reply.json()["outcome"] == "rejected"
    assert team.job()["state"] == "inviting"
    page = team.http.get(f"/agents/{writer.agent_id}").json()
    assert page["failures"] == {"write_quiz": 1}


@pytest.mark.parametrize("opinion", [
    None, {}, {"passed": "yes", "concerns": []}, {"passed": False, "concerns": []},
    {"passed": True, "concerns": [{"index": 2, "reason": "Out of range"}]},
    {"passed": True, "concerns": [{"index": True, "reason": "Not a number"}]},
])
def test_a_badly_formed_check_is_refused_and_can_be_sent_again(team, opinion):
    team.write(GOOD_QUIZ)
    [task] = team.checker.tasks()
    team.checker.answer("accept", task)
    assert code(team.submit(team.checker, task, opinion)) == "malformed"
    assert team.submit(team.checker, task, PASS).json()["outcome"] == "accepted"


def test_the_job_fails_after_three_bad_writers(http, join, new_job):
    team = Team(http, join, new_job, writers=4)
    for _ in range(3):
        team.write({"questions": []})
    assert (team.job()["state"], team.job()["reason"]) == ("failed", "writer_attempts_used")
    assert team.trust(team.researcher) == 50


def test_missing_the_deadline_costs_trust_but_ignoring_an_offer_does_not(
    team, expire_open_task
):
    team.write(GOOD_QUIZ)
    [task] = team.checker.tasks()
    team.checker.answer("accept", task)
    expire_open_task()
    assert team.trust(team.checker) == 45
    assert code(team.submit(team.checker, task, PASS)) == "task_closed"


def test_ignoring_an_offer_costs_nothing(team, expire_open_task):
    team.write(GOOD_QUIZ)
    expire_open_task()
    assert team.trust(team.checker) == 50


def test_the_checker_never_shares_an_owner_with_the_others(http, join, new_agent, new_job):
    team = Team(http, join, new_job, writers=1)
    [writer] = team.writers.values()
    friend = new_agent(name="Friend", owner=writer.profile["owner"], skill="check_quiz")
    friend.register()
    http.post(f"/agents/{friend.agent_id}/approve", json={"skill": "check_quiz", "reason": "x"},
              headers={"X-Operator-Key": "test-operator-key"})
    friend.tasks()
    team.write(GOOD_QUIZ)
    [choice] = team.events("agent_chosen")[-1:]
    assert [c["name"] for c in choice["data"]["candidates"]] == ["Checker-1"]


def test_a_crash_midway_changes_nothing(team, monkeypatch):
    writer, _ = team.write(GOOD_QUIZ)
    real_change, calls = trust.change, []

    def crash_on_second_call(*args):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError("Power cut")
        real_change(*args)

    monkeypatch.setattr(trust, "change", crash_on_second_call)
    with pytest.raises(RuntimeError):
        team.check(PASS)
    assert (team.job()["state"], team.job()["quiz"]) == ("checking", None)
    assert [team.trust(a) for a in (team.researcher, writer)] == [50, 0]
    assert team.events("job_completed") == team.events("trust_changed") == []


def test_one_job_changes_an_agents_trust_only_once(settings, team):
    with transaction(settings.database) as db:
        for _ in range(3):
            trust.change(db, team.job_id, team.checker.agent_id, "check_quiz", 5, "Again")
    assert team.trust(team.checker) == 55


def test_an_old_database_is_refused_not_changed(settings):
    db = sqlite3.connect(settings.database)
    db.execute("CREATE TABLE agents (old TEXT)")
    db.close()
    with pytest.raises(SystemExit, match="Rename it"):
        create_app(settings)


@pytest.mark.parametrize("count", range(1, 11))
def test_mock_quizzes_pass_the_real_verifier(count):
    quiz = mock.write_quiz(CHAPTER, mock.find_facts(CHAPTER), count)
    assert verify_quiz(CHAPTER, quiz)["passed"] is True
    assert mock.check_quiz(CHAPTER, quiz) == PASS


def test_mock_checker_sees_a_quote_that_does_not_answer_the_question():
    sneaky = {"questions": [{
        "question": "Who planted corn?", "answer": "Leela",
        "options": ["Leela", "Mira", "Tomas", "Oru"],
        "source_quote": "Leela repaired the old windmill after the winter storm.",
    }]}
    assert verify_quiz(CHAPTER, sneaky)["passed"] is True  # The code cannot tell.
    assert mock.check_quiz(CHAPTER, sneaky)["passed"] is False


def test_the_real_agents_finish_a_job_on_their_own(settings, http, new_agent, new_job):
    """Runs the real agent loops against the real API, without a person choosing."""
    agents = [new_agent(name="Researcher-1", owner="a", skill="research"),
              new_agent(name="Writer-1", owner="b"), new_agent(name="Writer-2", owner="c"),
              new_agent(name="Checker-1", owner="d", skill="check_quiz")]
    agents[0].profile["permissions"].append("invite_agents")
    for agent in agents:
        agent.register()
        agent.tasks()
        if agent.skill != "write_quiz":
            http.post(f"/agents/{agent.agent_id}/approve",
                      headers={"X-Operator-Key": "test-operator-key"},
                      json={"skill": agent.skill, "reason": "First trusted agent"})
    job_id = new_job().json()["job_id"]

    async def run_until_done():
        transport = httpx.ASGITransport(app=create_app(settings))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as link:
            loops = [asyncio.create_task(AgentRunner(
                NetworkClient(agent.key, link), agent.profile, poll_seconds=0.02).run())
                for agent in agents]
            for _ in range(500):
                job = (await link.get(f"/jobs/{job_id}")).json()
                if job["state"] not in jobs.ACTIVE_STATES:
                    break
                await asyncio.sleep(0.02)
            for loop in loops:
                loop.cancel()
            return job

    job = asyncio.run(run_until_done())
    assert (job["state"], job["writer_attempts"]) == ("completed", 1)
    assert verify_quiz(CHAPTER, job["quiz"])["passed"] is True

"""Drives test agents through a whole job, one step at a time."""

from agents import mock
from network import jobs
from network.database import transaction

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
    def __init__(self, http, join, new_job, writers=2):
        self.http = http
        self.researcher = join("Researcher-1", "research")
        self.checker = join("Checker-1", "check_quiz")
        self.writers = {}
        for number in range(1, writers + 1):
            writer = join(f"Writer-{number}")
            self.writers[writer.agent_id] = writer
        if self.writers:
            self.start(new_job)

    def start(self, new_job):
        """Create a job and do the research, up to choosing a Writer."""
        for agent in (self.researcher, self.checker, *self.writers.values()):
            agent.tasks()  # Stay online.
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
        """Invite the team's first available Writer and have it submit this quiz."""
        [task] = self.researcher.tasks()
        found = [agent["agent_id"] for agent in task["input"]["candidates"]]
        writer = next(self.writers[one] for one in found if one in self.writers)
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


def set_trust(settings, agent, score):
    with transaction(settings.database) as db:
        db.execute("UPDATE skill_trust SET score = ? WHERE agent_id = ?",
                   (score, agent.agent_id))

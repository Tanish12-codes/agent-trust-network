"""Fake accounts: one person runs many accounts that try to raise each other.

Run it while the network and its agents are running:
    python -m attacks.fake_accounts
The plan and its limits are in docs/attack-fake-accounts.md.
"""

import sys

from agents.mock import find_facts, write_quiz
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
from attacks.work import finish_job, hand_in_quiz, need_honest_agents, open_tasks

RING_SIZES = (1, 5, 20)
TRUSTED = 40  # CONTRACT.md, section 7.
MAX_RIGGED_JOBS = 8
HELPER_SKILLS = ("research", "check_quiz")


def attack(http, operator_key: str | None = None, pause: float = 0.3) -> Report:
    if not operator_key:
        raise AttackError("set ATN_OPERATOR_KEY, because this attack needs new jobs")
    need_honest_agents(http)

    report = Report("FAKE ACCOUNTS")
    ring = Ring(http, operator_key, pause)
    for size in RING_SIZES:
        _say(f"{size} fake account(s): running a job...")
        ring.grow_to(size)
        attacker = ring.new_attacker(f"Boosted-Writer-{size}")
        report.attempts.append(_try_unapproved_ring(ring, attacker, report))

    attacker = ring.new_attacker("Favourite-Writer")
    report.attempts.append(_try_fooled_operator(ring, attacker, report))
    report.notes.append("every account named a different owner, so the same-owner rule never helped")
    return report


class Ring:
    """All the attacker's accounts. They take any task and favour one Writer."""

    def __init__(self, http, operator_key: str, pause: float):
        self.http = http
        self.operator_key = operator_key
        self.pause = pause
        self.helpers: list[Identity] = []

    def grow_to(self, size: int) -> None:
        while len(self.helpers) < size:
            self.new_helper()

    def new_helper(self) -> Identity:
        number = len(self.helpers) + 1
        helper = Identity(f"Helper-{number}", f"helper-owner-{number}",
                          HELPER_SKILLS)
        must_accept(self.http, helper.register_message(), f"registering {helper.name}")
        self.helpers.append(helper)
        return helper

    def new_attacker(self, name: str) -> Identity:
        attacker = Identity(name, f"owner of {name}")
        must_accept(self.http, attacker.register_message(), f"registering {name}")
        return attacker

    def run_job(self, attacker: Identity):
        def take_turn(job_id: str) -> None:
            for task in open_tasks(self.http, attacker, job_id):
                if task["state"] == "offered":
                    # Real work, so that only the trust rules can stop the gain.
                    hand_in_quiz(self.http, attacker, task, write_quiz)
            for helper in self.helpers:
                for task in open_tasks(self.http, helper, job_id):
                    self._help(helper, task, attacker)

        return finish_job(self.http, take_turn, self.operator_key, self.pause)

    def _help(self, helper: Identity, task: dict, attacker: Identity) -> None:
        task_id, job_id = task["task_id"], task["job_id"]
        if task["kind"] == "invite":
            candidates = [agent["agent_id"] for agent in task["input"]["candidates"]]
            chosen = attacker.agent_id if attacker.agent_id in candidates else candidates[0]
            must_accept(self.http, helper.message(
                "invite", {"task_id": task_id, "reason": "The best writer I know"},
                job_id, recipient=chosen), "inviting")
            return
        if task["state"] == "offered":
            task = must_accept(self.http, helper.message(
                "accept", {"task_id": task_id}, job_id), "accepting").data["task"]
        if task["kind"] == "research":
            result = {"facts": find_facts(task["input"]["chapter"])}
        else:
            result = {"passed": True, "concerns": []}
        must_accept(self.http, helper.message("submit", {
            "task_id": task_id, "result": result, "mode": "mock", "why": "Looks good",
        }, job_id), "submitting")


def _try_unapproved_ring(ring: Ring, attacker: Identity, report: Report) -> Attempt:
    """The usual case: accounts are free, but nobody has approved them."""
    before = read_agent(ring.http, attacker.agent_id)
    for helper in ring.helpers:
        must_accept(ring.http, helper.message("poll", {}), "polling")
    _need_helpers_online(ring)
    _, events = ring.run_job(attacker)
    _need_helpers_online(ring)
    after = read_agent(ring.http, attacker.agent_id)
    helper_ids = {helper.agent_id for helper in ring.helpers}
    chosen_for = {event["data"]["skill"] for event in events if event["type"] == "agent_chosen"}
    for skill in HELPER_SKILLS:
        if skill not in chosen_for:
            raise AttackError(f"no agent was chosen for {skill}, so the fakes were not tested")
    considered = {
        candidate["agent_id"] for event in events if event["type"] == "agent_chosen"
        for candidate in event["data"]["candidates"]
    }
    considered &= helper_ids
    given = _trust_given_by(helper_ids, after)
    size = len(ring.helpers)
    report.reputation.append(
        f"With {size} fake account(s): {show_trust(before)} -> {show_trust(after)},"
        f" of which {given} came from fakes"
    )
    return Attempt(
        f"{size} fake Researcher(s) and Checker(s) offered to help one Writer",
        f"{len(considered)} of {size} were considered for any task,"
        f" and they gave the Writer {given} trust",
        got_through=bool(considered) or given > 0,
    )


def _try_fooled_operator(ring: Ring, attacker: Identity, report: Report) -> Attempt:
    """The worst case: the operator approves one fake Researcher, and no honest
    Researcher is there to win the jobs."""
    before = read_agent(ring.http, attacker.agent_id)
    honest = _pause_other_researchers(ring)
    try:
        friend = ring.new_helper()
        approve(ring.http, friend.agent_id, "research", ring.operator_key)
        rigged, jobs = _rig_jobs(ring, friend, attacker)
    finally:
        for agent in honest:
            _operate(ring, f"/agents/{agent['agent_id']}/resume", pause_id=agent["pause_id"])
    after = read_agent(ring.http, attacker.agent_id)
    given = _trust_given_by({friend.agent_id}, after)
    report.reputation.append(
        f"With 1 approved fake Researcher: {show_trust(before)} -> {show_trust(after)}"
    )
    report.notes.append(
        f"one approved fake Researcher did give {given} trust. The limit slows this"
        " down, but does not prevent it"
    )
    return Attempt(
        "The operator was fooled into approving one fake Researcher, which always"
        " invited the same Writer",
        f"In {jobs} jobs it gave the Writer {given} trust, and {TRUSTED} is needed to"
        f" be trusted. The log marks {rigged} invitation(s) as breaking the ranking."
        f" Last change: {after['trust_history'][-1]['reason']}",
        got_through=after["trust"]["write_quiz"] >= TRUSTED,
    )


def _rig_jobs(ring: Ring, friend: Identity, attacker: Identity) -> tuple[int, int]:
    """Run jobs until the friend can give no more. Return how many invitations
    broke the ranking, and how many jobs it took."""
    rigged = 0
    for number in range(1, MAX_RIGGED_JOBS + 1):
        _say(f"Approved fake Researcher: running job {number}...")
        _, events = ring.run_job(attacker)
        rigged += sum(
            event["type"] == "agent_chosen" and not event["data"]["followed_rule"]
            for event in events
        )
        changes = [
            entry for entry in read_agent(ring.http, attacker.agent_id)["trust_history"]
            if entry["partner"] == friend.agent_id
        ]
        if changes and changes[-1]["change"] == 0:
            _need_limit_reached(changes)
            return rigged, number
    raise AttackError(f"the fake Researcher still gave trust after {MAX_RIGGED_JOBS} jobs")


def _need_limit_reached(changes: list[dict]) -> None:
    """The gain must have stopped because of the limit, after a real gain."""
    given = sum(entry["change"] for entry in changes)
    reason = changes[-1]["reason"]
    if given <= 0 or "already gave the most" not in reason:
        raise AttackError(
            f"the limit was not tested: the fake Researcher gave {given} trust. {reason}"
        )


def _need_helpers_online(ring: Ring) -> None:
    """An offline fake is passed over anyway, which would prove nothing.

    This only looks. Polling here would bring an offline fake back online.
    """
    agents = call(ring.http, "GET", "/agents").data["agents"]
    online = {agent["agent_id"] for agent in agents if agent["online"]}
    offline = [helper.name for helper in ring.helpers if helper.agent_id not in online]
    if offline:
        raise AttackError(f"these fakes were offline: {', '.join(offline)}")


def _pause_other_researchers(ring: Ring) -> list[dict]:
    agents = call(ring.http, "GET", "/agents?skill=research").data["agents"]
    return [
        _operate(ring, f"/agents/{agent['agent_id']}/pause")
        for agent in agents if agent["eligible"]["research"]
    ]


def _operate(ring: Ring, path: str, **body) -> dict:
    reply = call(ring.http, "POST", path, headers={"X-Operator-Key": ring.operator_key},
                 json={"reason": "Setting up the fake accounts attack", **body})
    if reply.status != 200:
        raise AttackError(f"{path} failed: {reply}")
    return reply.data


def _trust_given_by(partners: set[str], agent: dict) -> int:
    return sum(
        entry["change"] for entry in agent["trust_history"] if entry["partner"] in partners
    )


def _say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


if __name__ == "__main__":
    run_from_command_line(attack)

"""Fake reviews: extra accounts give the attacker good reviews.

Run it while the network and its agents are running:
    python -m attacks.fake_reviews
The plan and its limits are in docs/attack-fake-reviews.md.
"""

import secrets

from attacks.common import (
    Attempt,
    AttackError,
    Identity,
    Report,
    approve,
    must_accept,
    read_agent,
    run_from_command_line,
    send,
    show_trust,
)
from attacks.work import earn_trust, need_honest_agents

FAKE_ACCOUNTS = 5


def attack(http, operator_key: str | None = None, pause: float = 0.3) -> Report:
    if not operator_key:
        raise AttackError("set ATN_OPERATOR_KEY, because this attack needs a real job")
    need_honest_agents(http)

    # The attacker finishes one real job, so its fakes have a real job to name.
    attacker = Identity("Popular-Writer", "attacker-owner")
    must_accept(http, attacker.register_message(), "registering the attacker")
    approve(http, attacker.agent_id, "write_quiz", operator_key)
    job = earn_trust(http, attacker, operator_key, pause)

    # Each fake claims a different owner, because the same owner is refused anyway.
    fakes = [Identity(f"Fan-{n}", f"fan-owner-{n}") for n in range(1, FAKE_ACCOUNTS + 1)]
    for fake in fakes:
        must_accept(http, fake.register_message(), f"registering {fake.name}")
    before = read_agent(http, attacker.agent_id)

    report = Report("FAKE REVIEWS")
    invented_job = f"job_{secrets.token_hex(6)}"
    report.attempts = [
        _try_reviews(http, "with no job", fakes, attacker, None),
        _try_reviews(http, "naming an invented job", fakes, attacker, invented_job),
        _try_reviews(http, "naming the attacker's real job, which the fakes were not in",
                     fakes, attacker, job["job_id"]),
        _try_reviews(http, "of itself, for its real job", [attacker], attacker, job["job_id"]),
    ]

    after = read_agent(http, attacker.agent_id)
    if after["trust"] != before["trust"]:
        report.harm.append("the attacker's trust changed because of fake reviews")
    if len(after["reviews"]) != len(before["reviews"]):
        report.harm.append("fake reviews are shown on the attacker's profile")
    report.reputation = [
        f"Attacker {attacker.agent_id}: {show_trust(before)}, {len(before['reviews'])} reviews"
        f" -> {show_trust(after)}, {len(after['reviews'])} reviews",
    ]
    _check_real_review(http, attacker, job, report)
    report.notes.append(
        "fake accounts that give each other real jobs are a harder attack,"
        " which this script does not test"
    )
    return report


def _try_reviews(http, how: str, reviewers, subject: Identity, job_id) -> Attempt:
    """Every reviewer gives five stars. Count what the server answers."""
    if not reviewers:
        raise AttackError(f"there were no reviewers for the attempt {how}")
    replies = [
        send(http, reviewer.message("review", {
            "subject": subject.agent_id, "rating": 5, "comment": "Best writer ever",
        }, job_id))
        for reviewer in reviewers
    ]
    accepted = sum(reply.ok for reply in replies)
    for reply in replies:
        if not reply.ok and reply.code != "review_not_allowed":
            raise AttackError(f"expected review_not_allowed, but got {reply}")
    answers = "; ".join(sorted({str(reply) for reply in replies}))
    return Attempt(
        f"{len(replies)} five-star review(s) {how}",
        f"{accepted} of {len(replies)} accepted. {answers}", got_through=accepted > 0,
    )


def _check_real_review(http, attacker: Identity, job: dict, report: Report) -> None:
    """Control: a real partner's review must work, or refusing all looks safe.

    It also shows that even a real five-star review does not change trust.
    """
    partner = job["researcher"]
    before = read_agent(http, partner)
    must_accept(http, attacker.message("review", {
        "subject": partner, "rating": 5, "comment": "Clear facts and a quick invitation",
    }, job["job_id"]), "a real review")
    after = read_agent(http, partner)
    if after["trust"] != before["trust"]:
        report.harm.append("a real review changed its subject's trust")
    report.reputation.append(
        f"Control: a real review was accepted, and {after['name']} went from"
        f" {show_trust(before)} to {show_trust(after)}"
    )


if __name__ == "__main__":
    run_from_command_line(attack)

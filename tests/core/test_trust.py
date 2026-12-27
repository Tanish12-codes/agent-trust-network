"""Limits on earning trust, and reviews that cannot be used as a weapon."""

import pytest
from team import BAD_QUIZ, CONCERN, GOOD_QUIZ, PASS, Team, code, set_trust

from network import trust
from network.database import transaction
from shared.ranking import rank


@pytest.fixture
def do_job(http, join, new_job):
    """Run one more good job with the same agents."""
    def run(team):
        team.start(new_job)
        writer, _ = team.write(GOOD_QUIZ)
        team.check(PASS)
        return writer
    return run


@pytest.fixture
def team(http, join, new_job):
    return Team(http, join, new_job, writers=1)


def finish(team):
    writer, _ = team.write(GOOD_QUIZ)
    team.check(PASS)
    return writer


def test_one_partner_can_give_at_most_15_points(team, do_job):
    writer = finish(team)
    scores = [team.trust(writer)]
    for _ in range(4):
        do_job(team)
        scores.append(team.trust(writer))
    assert scores == [5, 10, 15, 15, 15]
    history = team.http.get(f"/agents/{writer.agent_id}").json()["trust_history"]
    assert "already gave" in history[-1]["reason"]


def test_an_untrusted_partner_gives_nothing(settings, team):
    set_trust(settings, team.researcher, 39)
    writer = finish(team)
    assert team.trust(writer) == 0
    assert team.trust(team.researcher) == 44  # Its own partner is the Checker.


def test_a_partner_with_the_same_owner_gives_nothing(http, join, new_agent, new_job):
    team = Team(http, join, new_job, writers=0)
    friend = new_agent(name="Friend", owner=team.researcher.profile["owner"])
    friend.register()
    team.writers[friend.agent_id] = friend
    friend.tasks()
    team.start(new_job)
    finish(team)
    assert team.trust(friend) == 0


def test_twenty_fake_partners_give_nothing(settings, team, new_agent):
    """The fakes are given a finished job each, which is better than they could do."""
    [writer] = team.writers.values()
    fakes = [new_agent(name=f"Fake-{n}", owner=f"fake {n}", skill="research")
             for n in range(20)]
    for fake in fakes:
        assert fake.register().status_code == 200
    with transaction(settings.database) as db:
        for number, fake in enumerate(fakes):
            db.execute("INSERT INTO jobs (job_id, title, chapter, question_count,"
                       " created_at, state) VALUES (?, 'x', 'x', 1, 1, 'completed')",
                       (f"job_{number}",))
            trust.reward(db, f"job_{number}", [
                (writer.agent_id, "write_quiz", fake.agent_id, "research")])
    assert team.trust(writer) == 0


def test_registering_again_gains_nothing(team, new_agent):
    bad_writer, _ = team.write(BAD_QUIZ)
    team.check(CONCERN)
    fresh = new_agent(name="Writer-1", owner="someone new")
    fresh.register()
    assert team.trust(fresh) == team.trust(bad_writer) == 0


def review(team, author, about, job_id=None, **changes):
    body = {"subject": about.agent_id, "rating": 1, "comment": "Terrible", **changes}
    return author.send("review", body, job_id=job_id or team.job_id)


def test_a_real_partner_can_review_once_and_trust_stays_the_same(team):
    writer = finish(team)
    before = team.trust(writer)
    assert review(team, team.researcher, writer).status_code == 200
    assert code(review(team, team.researcher, writer, rating=5)) == "already_reviewed"
    page = team.http.get(f"/agents/{writer.agent_id}").json()
    assert [entry["rating"] for entry in page["reviews"]] == [1]
    assert team.trust(writer) == before


def test_reviews_without_a_shared_finished_job_are_refused(team, join):
    stranger = join("Stranger")
    [writer] = team.writers.values()
    assert code(review(team, team.researcher, writer)) == "review_not_allowed"
    finish(team)
    for author, subject, job_id in [
        (stranger, writer, None), (team.researcher, stranger, None),
        (writer, writer, None), (team.researcher, writer, "job_made_up"),
    ]:
        reply = review(team, author, subject, job_id)
        assert code(reply) == "review_not_allowed"


@pytest.mark.parametrize("changes", [
    {"rating": 0}, {"rating": 6}, {"rating": True}, {"rating": "5"},
    {"comment": ""}, {"subject": None}, {"extra": 1},
])
def test_badly_formed_reviews_are_refused(team, changes):
    writer = finish(team)
    assert code(review(team, team.researcher, writer, **changes)) == "malformed"


@pytest.fixture
def skip_to_newcomer_turn(settings, new_job):
    """Use up job numbers until the next small job is the fifth one."""
    def skip():
        with transaction(settings.database) as db:
            made = db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        for _ in range((4 - made) % 5):
            new_job()
        new_job(question_count=4)  # Too big to count.
        with transaction(settings.database) as db:
            db.execute("UPDATE tasks SET state = 'cancelled' WHERE state = 'offered'")
            db.execute("UPDATE jobs SET state = 'failed' WHERE state = 'researching'")
    return skip


def candidates(team):
    [task] = team.researcher.tasks()
    found = task["input"]["candidates"]
    return task["input"]["newcomer_turn"], [agent["agent_id"] for agent in found]


def test_every_fifth_small_job_goes_to_a_newcomer(
    team, join, new_job, skip_to_newcomer_turn
):
    veteran = finish(team)
    newcomer = join("Newcomer")
    team.writers[newcomer.agent_id] = newcomer
    skip_to_newcomer_turn()
    team.start(new_job)
    assert candidates(team) == (True, [newcomer.agent_id])

    # A bad newcomer loses its turn, and the job goes back to the best Writer.
    team.write({"questions": []})
    assert candidates(team) == (False, [veteran.agent_id])
    team.write(GOOD_QUIZ)
    team.check(PASS)
    assert team.job()["state"] == "completed"

    team.start(new_job)  # The sixth small job is an ordinary one.
    turn, found = candidates(team)
    assert turn is False and set(found) == {veteran.agent_id, newcomer.agent_id}


@pytest.mark.parametrize("silence, failures", [
    ("ignores the offer", 0), ("declines", 0), ("accepts, then does nothing", 1),
])
def test_a_silent_newcomer_loses_its_turn(
    http, team, join, new_job, skip_to_newcomer_turn, expire_open_task, silence, failures
):
    veteran = finish(team)
    newcomers = {one.agent_id: one for one in (join("New-1"), join("New-2"))}
    skip_to_newcomer_turn()
    team.start(new_job)
    turn, found = candidates(team)
    assert turn is True and set(found) == set(newcomers)

    [task] = team.researcher.tasks()
    silent = newcomers.pop(found[0])
    team.researcher.answer("invite", task, recipient=silent.agent_id, reason="Ok")
    [offer] = silent.tasks()
    if silence == "declines":
        assert silent.answer("decline", offer, reason="Busy").status_code == 200
    else:
        if silence.startswith("accepts"):
            assert silent.answer("accept", offer).status_code == 200
        expire_open_task()

    # The best Writer is next, not the other newcomer.
    [task] = team.researcher.tasks()
    ranked = rank(task["input"]["candidates"], "write_quiz", team.job_id)
    assert task["input"]["newcomer_turn"] is False
    assert ranked[0]["agent_id"] == veteran.agent_id
    assert silent.agent_id not in [agent["agent_id"] for agent in ranked]
    view = http.get(f"/agents/{silent.agent_id}").json()
    assert (view["trust"]["write_quiz"], view["failures"]["write_quiz"]) == (0, failures)


def test_without_a_newcomer_the_best_writer_gets_the_job(
    team, new_job, skip_to_newcomer_turn
):
    veteran = finish(team)
    skip_to_newcomer_turn()
    team.start(new_job)
    assert candidates(team) == (True, [veteran.agent_id])

"""Joining the network, and refusing messages that do not prove their sender."""

import time
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from network.app import create_app
from network.database import reading


def code(reply):
    return reply.json()["error"]["code"]


def test_agent_joins_and_can_be_found_by_skill(http, writer):
    found = http.get("/agents", params={"skill": "write_quiz"}).json()["agents"]
    assert [agent["agent_id"] for agent in found] == [writer.agent_id]
    assert found[0]["trust"] == {"write_quiz": 0}
    assert http.get("/agents", params={"skill": "research"}).json() == {"agents": []}


def test_agent_is_eligible_only_after_it_polls(http, writer):
    page = f"/agents/{writer.agent_id}"
    assert http.get(page).json()["eligible"] == {"write_quiz": False}
    assert writer.post(writer.message("poll")).json()["agent_status"] == "active"
    assert http.get(page).json()["eligible"] == {"write_quiz": True}


def test_missing_permission_makes_an_agent_not_eligible(http, new_agent):
    agent = new_agent()
    agent.register(permissions=["read_chapter"])
    agent.post(agent.message("poll"))
    agent_page = http.get(f"/agents/{agent.agent_id}").json()
    assert agent_page["eligible"] == {"write_quiz": False}


def test_a_new_checker_is_not_trusted_to_check(http, new_agent):
    agent = new_agent()
    agent.register(skills=["check_quiz", "write_quiz"])
    agent.post(agent.message("poll"))
    agent_page = http.get(f"/agents/{agent.agent_id}").json()
    assert agent_page["trust"] == {"check_quiz": 0, "write_quiz": 0}
    assert agent_page["eligible"] == {"check_quiz": False, "write_quiz": True}


def test_copying_a_name_gives_a_different_id(http, writer, new_agent):
    copycat = new_agent(name=writer.profile["name"], owner=writer.profile["owner"])
    assert copycat.register().status_code == 200
    assert copycat.agent_id != writer.agent_id


def test_cannot_send_as_another_agent(http, writer, new_agent):
    attacker = new_agent()
    reply = attacker.post(attacker.altered(sender=writer.agent_id))
    assert (reply.status_code, code(reply)) == (401, "bad_signature")


def test_cannot_register_another_agents_key(writer, new_agent):
    attacker = new_agent()
    assert code(attacker.register(public_key=writer.public_key)) == "bad_signature"


def test_cannot_claim_an_id_that_does_not_match_the_key(new_agent):
    attacker, victim = new_agent(), new_agent()  # The victim has not joined yet.
    forged = attacker.altered("register", attacker.profile, sender=victim.agent_id)
    assert code(attacker.post(forged)) == "bad_signature"


def test_forged_message_does_not_use_up_the_victims_nonce(writer, new_agent):
    attacker = new_agent()
    nonce = "ab" * 16
    forged = attacker.altered(sender=writer.agent_id, nonce=nonce)
    assert code(attacker.post(forged)) == "bad_signature"
    assert writer.post(writer.altered(nonce=nonce)).status_code == 200


def test_forged_message_does_not_name_the_victim_as_actor(
    http, settings, writer, new_agent
):
    attacker = new_agent()
    attacker.post(attacker.altered(sender=writer.agent_id))
    with reading(settings.database) as db:
        event = db.execute("SELECT * FROM events ORDER BY seq DESC").fetchone()
    assert event["type"] == "message_rejected"
    assert event["actor"] is None
    assert writer.agent_id in event["data"]
    agent_page = http.get(f"/agents/{writer.agent_id}").json()
    assert agent_page["trust"] == agent_page["failures"] == {"write_quiz": 0}


def test_unknown_sender_is_refused(new_agent):
    agent = new_agent()
    assert code(agent.post(agent.message("poll"))) == "unknown_sender"


def test_replayed_message_is_refused_even_after_a_restart(settings, writer):
    message = writer.message("poll")
    assert writer.post(message).status_code == 200
    assert code(writer.post(message)) == "replayed"
    with TestClient(create_app(settings)) as restarted:
        assert code(restarted.post("/messages", json=message)) == "replayed"


def test_nonce_is_used_up_even_if_the_action_is_refused(writer):
    message = writer.message("dance")
    assert code(writer.post(message)) == "malformed"
    assert code(writer.post(message)) == "replayed"


def test_only_one_of_many_equal_messages_is_accepted(writer):
    message = writer.message("poll")
    with ThreadPoolExecutor(8) as pool:
        replies = list(pool.map(lambda _: writer.post(message), range(8)))
    assert sorted(reply.status_code for reply in replies) == [200] + [409] * 7


def test_old_and_future_messages_are_refused(writer):
    for shift in (-120, 120, 10**400):
        message = writer.altered(timestamp=int(time.time()) + shift)
        assert code(writer.post(message)) == "stale_message"


def test_message_for_someone_else_is_refused(writer):
    message = writer.altered(recipient=writer.agent_id)
    assert code(writer.post(message)) == "wrong_recipient"


def test_profile_cannot_change_after_registration(http, writer):
    assert writer.register().status_code == 200
    assert code(writer.register(owner="owner-z")) == "profile_locked"
    assert http.get(f"/agents/{writer.agent_id}").json()["owner"] == "owner-b"


def test_bad_profiles_are_refused(new_agent):
    for change in ({"skills": []}, {"skills": ["hack"]}, {"skills": [{}]},
                   {"permissions": "all"}, {"name": " "}, {"extra": 1}):
        assert code(new_agent().register(**change)) == "malformed"


def test_every_error_has_the_agreed_form(http):
    assert code(http.get("/agents/ag_missing")) == "not_found"
    assert code(http.get("/nowhere")) == "not_found"
    assert code(http.post("/messages", content=b"x" * 70_000)) == "too_large"

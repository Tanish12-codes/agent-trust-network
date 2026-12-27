"""The fake accounts attack, run against a real server with real agents."""

from attacks.common import approve, call, read_agent
from attacks.fake_accounts import Ring, _pause_other_researchers, _rig_jobs, attack

KEY = "test-operator-key"


def test_attack_on_a_live_network(live_network):
    report = attack(live_network, KEY, pause=0.02)
    *unapproved, fooled = report.attempts
    assert [a.response.split(" were ")[0] for a in unapproved] == [
        "0 of 1", "0 of 5", "0 of 20"
    ]
    assert not any(attempt.got_through for attempt in report.attempts)
    assert "gave the Writer 15 trust" in fooled.response
    assert "already gave" in fooled.response

    agents = call(live_network, "GET", "/agents").data["agents"]
    owners = [agent["owner"] for agent in agents]
    assert len(set(owners)) == len(owners)  # No two accounts share an owner.
    assert all(agent["status"] == "active" for agent in agents)  # Pauses are undone.


def test_three_fooled_approvals_do_get_through(live_network):
    """Known limit: the operator is the root of trust. Each approved fake adds up
    to 15, so three of them make a Writer trusted."""
    ring = Ring(live_network, KEY, pause=0.02)
    attacker = ring.new_attacker("Favourite-Writer")
    for expected in (15, 30, 45):
        _pause_other_researchers(ring)
        friend = ring.new_helper()
        approve(live_network, friend.agent_id, "research", KEY)
        _rig_jobs(ring, friend, attacker)
        trust = read_agent(live_network, attacker.agent_id)["trust"]["write_quiz"]
        assert trust == expected

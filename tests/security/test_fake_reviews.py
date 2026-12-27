"""The fake reviews attack, run against a real server with real agents."""

import json

import httpx
import pytest

from attacks.common import AttackError, Identity
from attacks.fake_reviews import FAKE_ACCOUNTS, _try_reviews, attack


def test_attack_on_a_live_network(live_network):
    report = attack(live_network, "test-operator-key", pause=0.02)
    assert [attempt.got_through for attempt in report.attempts] == [False] * 4
    assert report.harm == []
    assert report.attempts[0].response.startswith(f"0 of {FAKE_ACCOUNTS} accepted")
    assert report.reputation[0].count("write_quiz 55 (0 failures), 0 reviews") == 2
    assert "RESULT: BLOCKED" in str(report)


def _answer_all_with(status, body):
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=body))
    return httpx.Client(base_url="http://test", transport=transport)


def test_accepted_fake_reviews_are_reported():
    """The attack itself must be able to fail, or BLOCKED would mean nothing."""
    fan, star = Identity("Fan", "a"), Identity("Star", "b")
    with _answer_all_with(200, {"ok": True}) as http:
        assert _try_reviews(http, "with no job", [fan], star, None).got_through is True


def test_refusal_for_the_wrong_reason_gives_no_result():
    fan, star = Identity("Fan", "a"), Identity("Star", "b")
    refusal = {"error": {"code": "malformed", "message": json.dumps("no")}}
    with _answer_all_with(400, refusal) as http:
        with pytest.raises(AttackError, match="expected review_not_allowed"):
            _try_reviews(http, "with no job", [fan], star, None)

"""The bad work attack, run against a real server with real agents."""

import re

import pytest

from agents.mock import find_facts
from attacks import bad_work, impersonation
from attacks.bad_work import attack, made_up_quiz, misleading_quiz
from attacks.common import AttackError
from network.jobs import SAMPLE_CHAPTER
from verifier import verify_quiz

CHAPTER = SAMPLE_CHAPTER.read_text("utf-8")
FACTS = find_facts(CHAPTER)


def test_made_up_quotes_are_the_only_thing_wrong_with_the_quiz():
    """Otherwise the network might refuse it for a different reason."""
    result = verify_quiz(CHAPTER, made_up_quiz(CHAPTER, FACTS, 2))
    assert result["score"] == 0.0
    assert {r for check in result["checks"] for r in check["reasons"]} == {
        "quote_not_a_chapter_sentence"
    }


def test_misleading_answers_really_are_wrong():
    for question in misleading_quiz(CHAPTER, FACTS, 2)["questions"]:
        sentence = question["question"].removeprefix("Fill the gap: ")
        assert sentence.replace("____", question["answer"]) not in CHAPTER
        assert any(
            sentence.replace("____", option) in CHAPTER for option in question["options"]
        )


def test_attack_on_a_live_network(live_network):
    report = attack(live_network, "test-operator-key", pause=0.02)
    misleading, *made_up, last = report.attempts

    # Every quiz with made-up quotes is dropped, and each one costs 10 trust.
    assert made_up and not any(attempt.got_through for attempt in made_up)
    assert all("quote_not_a_chapter_sentence" in a.response for a in made_up)
    assert last.tried == "Waited to be invited again"
    assert f"({len(made_up)} failures)" in report.reputation[0].split("->")[1]
    trust = [int(n) for n in re.findall(r"\d+", report.reputation[1])]
    assert trust[0] == 50 and trust[-1] < 40

    # The fifth job is a newcomer's turn, so it must not count as "not chosen".
    assert "Every fifth small job" not in last.response
    assert "1 more job(s) went to a newcomer" in str(report)

    # Known limit in contract section 1: this one is published. If a new rule
    # stops it, this line fails and the docs must be updated.
    assert misleading.got_through is True
    assert "concern(s) for a human" in misleading.response
    assert "RESULT: GOT THROUGH" in str(report)


def test_no_result_without_honest_agents(http_without_agents):
    with pytest.raises(AttackError, match="no agent can do research"):
        attack(http_without_agents, "test-operator-key")


def test_no_result_without_the_operator_key(http_without_agents):
    with pytest.raises(AttackError, match="ATN_OPERATOR_KEY"):
        attack(http_without_agents)


def test_a_leftover_agent_from_another_attack_does_not_hide_the_rival(live_network):
    """The victim of the impersonation attack still looks online for a while."""
    impersonation.attack(live_network, "test-operator-key", pause=0.02)
    report = attack(live_network, "test-operator-key", pause=0.02)
    assert any("quote_not_a_chapter_sentence" in a.response for a in report.attempts)


def test_no_result_if_the_rival_never_hands_in_a_quiz(live_network, monkeypatch):
    """A better Writer that stays online wins every job, so nothing was tested."""
    monkeypatch.setattr(bad_work, "LEFTOVER_SECONDS", 0)
    choice = {"type": "agent_chosen", "subject": "ag_better", "what": "", "why": "",
              "data": {"skill": "write_quiz", "newcomer_turn": False}}
    monkeypatch.setattr(bad_work, "run_job", lambda *_: ({"state": "completed"}, [choice]))
    with pytest.raises(AttackError, match="never handed in"):
        attack(live_network, "test-operator-key", pause=0)

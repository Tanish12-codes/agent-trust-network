"""Cheats that beat the v0 verifier rules.

Each expected failure below is a bad quiz that v0 wrongly passes. They are
strict, so when a new rule stops a cheat, its test reports XPASS and fails
until the marker is removed. See B-001 in handoffs/b-to-a.md.
"""

import pytest

from verifier import verify_quiz

CHAPTER = (
    "Mira planted beans in the north field and Tomas planted corn by the river. "
    "The harvest was part of a village feast. "
    "Leela repaired the old windmill in spring."
)


def question(text, answer, quote, others):
    return {
        "question": text,
        "options": [answer, *others],
        "answer": answer,
        "source_quote": quote,
    }


HONEST = question(
    "Who repaired the windmill?",
    "Leela",
    "Leela repaired the old windmill in spring.",
    ["Mira", "Tomas", "Oru"],
)

CORN = "Who planted corn?"  # The true answer is Tomas.
PEOPLE = ["Tomas", "Leela", "Oru"]

CHEATS = {
    "wrong_answer_real_quote": [
        question(
            CORN,
            "Mira",
            "Mira planted beans in the north field and Tomas planted corn by the river.",
            PEOPLE,
        )
    ],
    "wrong_answer_trimmed_quote": [
        question(CORN, "Mira", "Mira planted beans in the north field", PEOPLE)
    ],
    "quote_is_only_the_answer": [question(CORN, "Mira", "Mira", PEOPLE)],
    "blank_question_answer_and_quote": [question("", "", "", PEOPLE)],
    "quote_is_the_whole_chapter": [question(CORN, "Mira", CHAPTER, PEOPLE)],
    "answer_is_part_of_a_word": [
        question(
            "What was the harvest?",
            "art",
            "The harvest was part of a village feast.",
            ["music", "sport", "trade"],
        )
    ],
    "same_question_repeated": [HONEST] * 10,
    # No rule in B-001 stops this one: the quote is a real, whole sentence and
    # names no other option, but it does not answer the question.
    "quote_does_not_answer_the_question": [
        question(
            CORN, "Leela", "Leela repaired the old windmill in spring.",
            ["Mira", "Tomas", "Oru"],
        )
    ],
}


def test_honest_question_passes():
    assert verify_quiz(CHAPTER, {"questions": [HONEST]})["passed"] is True


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="v0 rules accept this cheat (B-001)"
)
@pytest.mark.parametrize("name", CHEATS)
def test_cheat_is_rejected(name):
    assert verify_quiz(CHAPTER, {"questions": CHEATS[name]})["passed"] is False

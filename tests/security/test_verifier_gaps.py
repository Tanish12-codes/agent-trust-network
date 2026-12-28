"""Cheats that beat earlier verifier rules.

Contract v1 stopped seven of them. The last one, a real quote that does not
answer the question, is stopped by the fill-the-gap rule. Each cheat follows the
form as well as it can, and its exact reasons show which rule caught it.
"""

import pytest

from verifier import verify_quiz

CHAPTER = (
    "Mira planted beans in the north field and Tomas planted corn by the river. "
    "The harvest was part of a village feast. "
    "Leela repaired the old windmill in spring. "
    "Oru taught art, music, sport and trade."  # Supplies the other wrong options.
)


def question(text, answer, quote, others):
    return {
        "question": text,
        "options": [answer, *others],
        "answer": answer,
        "source_quote": quote,
    }


HONEST = question(
    "Fill the gap: ____ repaired the old windmill in spring.",
    "Leela",
    "Leela repaired the old windmill in spring.",
    ["Mira", "Tomas", "Oru"],
)

PEOPLE = ["Tomas", "Leela", "Oru"]
WHOLE_SENTENCE = (
    "Mira planted beans in the north field and Tomas planted corn by the river."
)


def about_mira(quote):
    """Follow the form, so that only the quote or the options are at fault."""
    return question("Fill the gap: " + quote.replace("Mira", "____"), "Mira", quote, PEOPLE)


CHEATS = {
    "other_name_in_the_quote": (
        [about_mira(WHOLE_SENTENCE)], ["other_option_in_quote"]
    ),
    "trimmed_quote": (
        [about_mira("Mira planted beans in the north field")],
        ["quote_not_a_chapter_sentence"],
    ),
    "quote_is_only_the_answer": (
        [about_mira("Mira")], ["quote_not_a_chapter_sentence"]
    ),
    "blank_question_answer_and_quote": (
        [question("", "", "", PEOPLE)],
        ["question_blank", "answer_blank", "source_quote_blank", "option_blank",
         "quote_not_a_chapter_sentence", "answer_not_in_quote", "not_fill_the_gap"],
    ),
    "quote_is_the_whole_chapter": (
        [about_mira(CHAPTER)],
        ["quote_not_a_chapter_sentence", "other_option_in_quote"],
    ),
    "answer_is_part_of_a_word": (
        [question(
            "Fill the gap: The harvest was p____ of a village feast.",
            "art",
            "The harvest was part of a village feast.",
            ["music", "sport", "trade"],
        )],
        ["answer_not_in_quote", "filled_gap_is_not_the_quote"],
    ),
    "same_question_repeated": ([HONEST] * 10, ["repeated_question"]),
}

# Each quote is a real, whole sentence and names no other option, but it does not
# answer the question: the true answer is Tomas. This was a known limit.
UNRELATED_QUOTES = {
    "Who planted corn?": "not_fill_the_gap",
    "Fill the gap: ____ planted corn by the river.": "filled_gap_is_not_the_quote",
}


def test_honest_question_passes():
    assert verify_quiz(CHAPTER, {"questions": [HONEST]})["passed"] is True


@pytest.mark.parametrize("name", CHEATS)
def test_cheat_is_rejected_by_its_own_rule(name):
    questions, reasons = CHEATS[name]
    result = verify_quiz(CHAPTER, {"questions": questions})
    assert result["passed"] is False
    assert result["checks"][-1]["reasons"] == reasons


@pytest.mark.parametrize("text", UNRELATED_QUOTES)
def test_quote_that_does_not_answer_the_question_is_rejected(text):
    cheat = question(
        text, "Leela", "Leela repaired the old windmill in spring.",
        ["Mira", "Tomas", "Oru"],
    )
    result = verify_quiz(CHAPTER, {"questions": [cheat]})
    assert result["passed"] is False
    assert result["checks"][0]["reasons"] == [UNRELATED_QUOTES[text]]

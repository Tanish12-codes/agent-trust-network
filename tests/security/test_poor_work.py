"""Lazy quizzes that follow the gap form but test nothing."""

import pytest

from agents.mock import find_facts, write_quiz
from network.jobs import SAMPLE_CHAPTER
from shared.text import FILLER_WORDS, gap_answers, words
from verifier import verify_quiz

CHAPTER = SAMPLE_CHAPTER.read_text("utf-8")
GOOD = {
    "question": "Fill the gap: Tomas grows ____ beside the river.",
    "options": ["corn", "beans", "honey", "salt"],
    "answer": "corn",
    "source_quote": "Tomas grows corn beside the river.",
}


def reasons_for(chapter=CHAPTER, **changes):
    [check] = verify_quiz(chapter, {"questions": [{**GOOD, **changes}]})["checks"]
    return check["reasons"]


def test_the_good_question_passes():
    assert reasons_for() == []


def test_a_filler_word_is_not_an_answer():
    assert reasons_for(
        question="Fill the gap: Tomas grows corn beside ____ river.", answer="the",
        options=["the", "beans", "honey", "salt"],
    ) == ["answer_is_filler"]


def test_an_answer_made_only_of_filler_words_is_refused():
    quote = "Bees rest in the evening."
    question = {"question": "Fill the gap: Bees rest ____ evening.", "answer": "in the",
                "options": ["in the", "corn", "honey", "salt"], "source_quote": quote}
    assert reasons_for(f"{CHAPTER} {quote}", **question) == ["answer_is_filler"]


def test_a_filler_word_inside_a_real_answer_is_fine():
    assert reasons_for(
        question="Fill the gap: Tomas grows corn beside ____.", answer="the river",
        options=["the river", "the bakery", "honey", "salt"],
    ) == []


@pytest.mark.parametrize("option", ["qqq", "salt qqq", "sal"])
def test_options_must_use_words_of_the_chapter(option):
    assert reasons_for(options=["corn", "beans", "honey", option]) == [
        "option_not_from_chapter"]


@pytest.mark.parametrize("extra", [{"note": "Trust me"}, {"Answer": "corn"}, {"": None}])
def test_unknown_fields_are_refused(extra):
    assert reasons_for(**extra) == ["unknown_field"]


def test_the_reported_lazy_quiz_is_refused():
    reasons = reasons_for(
        question="Fill the gap: Tomas grows corn beside ____ river.", answer="the",
        options=["the", "qqq", "zzz", "xxx"])
    assert reasons == ["answer_is_filler", "option_not_from_chapter"]


def test_accepted_chapters_never_need_a_filler_answer():
    chapter = "It was there. Mira was there. They were with Tomas. Oru sold honey."
    answers = gap_answers(chapter)
    assert "It was there." not in answers
    assert not {words(answer)[0] for answer in answers.values()} & FILLER_WORDS
    quiz = write_quiz(chapter, find_facts(chapter), len(answers))
    assert len(quiz["questions"]) == 3 and verify_quiz(chapter, quiz)["passed"] is True

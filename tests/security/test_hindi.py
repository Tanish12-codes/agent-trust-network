"""Hindi words are compared whole, with their vowel signs."""

import unicodedata

import pytest

from agents.mock import find_facts, write_quiz
from shared.text import split_sentences, words
from verifier import verify_quiz

CHAPTER = (
    "मीरा ने दिन में बीज बोए। गाँव ने दान में अनाज दिया। "
    "दीन किसान नदी के पास रहता है। ज़मीन पर मक्का उगता है।"
)
OTHERS = ["अनाज", "किसान", "नदी"]


def ask(word, options=None):
    """A question whose answer, gap and quote all use this word."""
    return {
        "question": "Fill the gap: मीरा ने ____ में बीज बोए।",
        "options": options or [word, *OTHERS], "answer": word,
        "source_quote": f"मीरा ने {word} में बीज बोए।",
    }


def check(question, chapter=CHAPTER):
    return verify_quiz(chapter, {"questions": [question]})["checks"][0]["reasons"]


@pytest.mark.parametrize("text", ["दिन", "दान", "दीन", "क्षेत्र", "क्‍ष", "नहीं"])
def test_a_hindi_word_stays_whole(text):
    assert words(text) == (unicodedata.normalize("NFC", text),)


def test_words_that_differ_by_a_vowel_sign_are_different():
    assert len({words("दिन"), words("दान"), words("दीन")}) == 3


@pytest.mark.parametrize("text", ["\u093f", "\u200d", "\u200c\u0301", "- \u093e -"])
def test_a_mark_or_joiner_alone_is_not_a_word(text):
    assert words(text) == ()


def test_the_danda_ends_a_sentence():
    assert len(split_sentences(CHAPTER)) == 4


def test_the_true_word_passes_and_a_changed_vowel_sign_fails():
    assert check(ask("दिन")) == []
    assert check(ask("दान")) == ["quote_not_a_chapter_sentence"]


def test_options_that_differ_by_a_vowel_sign_are_not_copies():
    assert check(ask("दिन", ["दिन", "दान", "दीन", "नदी"])) == []


@pytest.mark.parametrize("quiz_form", ["NFC", "NFD"])
@pytest.mark.parametrize("chapter_form", ["NFC", "NFD"])
def test_an_honest_quiz_passes_in_either_unicode_form(chapter_form, quiz_form):
    chapter = unicodedata.normalize(chapter_form, CHAPTER + " Café Noé sells tea.")
    question = {
        "question": "Fill the gap: Café ____ sells tea.", "answer": "Noé",
        "options": ["Noé", *OTHERS], "source_quote": "Café Noé sells tea.",
    }
    question = {
        name: [unicodedata.normalize(quiz_form, one) for one in value]
        if isinstance(value, list) else unicodedata.normalize(quiz_form, value)
        for name, value in question.items()
    }
    assert check(question, chapter) == []
    quiz = write_quiz(chapter, find_facts(chapter), 5)
    assert len(quiz["questions"]) == 5 and verify_quiz(chapter, quiz)["passed"] is True


def test_english_words_are_unchanged():
    assert words("The old_mill's 3rd WHEEL, stopped!") == (
        "the", "old", "mill", "s", "3rd", "wheel", "stopped")

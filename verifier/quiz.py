"""Check a fill-the-gap quiz against the chapter it was made from.

Implements CONTRACT.md section 1. There is no network, database or LLM
here, so the same input always gives the same result.
"""

import re

from shared.text import FILLER_WORDS, WORD, fold, split_sentences, words

OPTION_COUNT = 4
FIELDS = {"question", "options", "answer", "source_quote"}
START = "Fill the gap: "
GAP = "____"
# One word, or a gap of exactly four underscores.
WORD_OR_GAP = re.compile(rf"{WORD.pattern}|(?<!_){GAP}(?!_)")


def verify_quiz(chapter_text: str, quiz: dict) -> dict:
    """Return the pass/fail result, the score and the reasons per question."""
    questions = quiz.get("questions") if isinstance(quiz, dict) else None
    if not isinstance(questions, list) or not questions:
        return {"passed": False, "score": 0.0, "checks": []}

    sentences = chapter_words = None
    if isinstance(chapter_text, str):
        chapter_words = set(words(chapter_text))
        sentences = {words(sentence) for sentence in split_sentences(chapter_text)}
    already_asked = set()
    checks = []
    for index, question in enumerate(questions):
        reasons = _find_problems(sentences, chapter_words, question, already_asked)
        checks.append({"index": index, "ok": not reasons, "reasons": reasons})

    valid = sum(check["ok"] for check in checks)
    return {
        "passed": valid == len(checks),
        "score": valid / len(checks),
        "checks": checks,
    }


def _find_problems(sentences, chapter_words, question, already_asked: set) -> list[str]:
    """Return every problem with one question. An empty list means valid.

    Adds the question's text to already_asked, so later copies are caught.
    """
    if sentences is None:
        return ["chapter_not_text"]
    problems = _find_shape_problems(question)
    if problems:
        return problems

    text = words(question["question"])
    answer = words(question["answer"])
    quote = words(question["source_quote"])
    options = [words(option) for option in question["options"]]

    for name, found in (("question", text), ("answer", answer), ("source_quote", quote)):
        if not found:
            problems.append(f"{name}_blank")
    if not all(options):
        problems.append("option_blank")
    if text and text in already_asked:
        problems.append("repeated_question")
    already_asked.add(text)
    if len(set(options)) != OPTION_COUNT:
        problems.append("duplicate_options")
    if answer not in options:
        problems.append("answer_not_in_options")
    if quote not in sentences:
        problems.append("quote_not_a_chapter_sentence")
    if not _contains(quote, answer):
        problems.append("answer_not_in_quote")
    if any(_contains(quote, option) for option in options if option != answer):
        problems.append("other_option_in_quote")
    if answer and FILLER_WORDS.issuperset(answer):
        problems.append("answer_is_filler")
    if not all(chapter_words.issuperset(option) for option in options):
        problems.append("option_not_from_chapter")
    return problems + _find_gap_problems(question["question"], answer, quote)


def _find_gap_problems(text: str, answer: tuple, quote: tuple) -> list[str]:
    """The question must be its own quote, with a gap wherever the answer was.

    Words are compared one by one. Replacing text would let "____s" filled with
    "bean" turn into the word "beans".
    """
    parts = WORD_OR_GAP.findall(fold(text.removeprefix(START)))
    if not text.startswith(START) or GAP not in parts:
        return ["not_fill_the_gap"]

    problems = []
    if _contains(parts, answer):
        problems.append("answer_visible_in_question")
    if not _fills_to(parts, answer, quote):
        problems.append("filled_gap_is_not_the_quote")
    return problems


def _fills_to(parts: list, answer: tuple, quote: tuple) -> bool:
    """True if filling every gap with the answer gives exactly the quote.

    Stops at the first difference, so a huge number of gaps costs nothing.
    """
    position = 0
    for part in parts:
        expected = answer if part == GAP else (part,)
        if not expected or quote[position:position + len(expected)] != expected:
            return False
        position += len(expected)
    return position == len(quote)


def _find_shape_problems(question) -> list[str]:
    """Check types first, because the other rules need text to compare."""
    if not isinstance(question, dict):
        return ["question_not_object"]

    problems = [
        f"{field}_not_text"
        for field in ("question", "answer", "source_quote")
        if not isinstance(question.get(field), str)
    ]
    options = question.get("options")
    if (
        not isinstance(options, list)
        or len(options) != OPTION_COUNT
        or not all(isinstance(option, str) for option in options)
    ):
        problems.append("options_not_four_strings")
    if not FIELDS.issuperset(question):
        problems.append("unknown_field")
    return problems


def _contains(parts, wanted: tuple) -> bool:
    """True if the wanted words appear next to each other, in order."""
    size = len(wanted)
    return size > 0 and any(
        parts[start] == wanted[0] and tuple(parts[start:start + size]) == wanted
        for start in range(len(parts) - size + 1)
    )

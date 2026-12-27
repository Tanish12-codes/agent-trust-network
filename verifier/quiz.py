"""Check a quiz against the chapter it was made from.

Implements CONTRACT.md section 1 (v1). There is no network, database or LLM
here, so the same input always gives the same result.
"""

import re

OPTION_COUNT = 4
WORD = re.compile(r"[^\W_]+")  # Letters and digits: \w without the underscore.
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")


def verify_quiz(chapter_text: str, quiz: dict) -> dict:
    """Return the pass/fail result, the score and the reasons per question."""
    questions = quiz.get("questions") if isinstance(quiz, dict) else None
    if not isinstance(questions, list) or not questions:
        return {"passed": False, "score": 0.0, "checks": []}

    sentences = _sentences(chapter_text) if isinstance(chapter_text, str) else None
    already_asked = set()
    checks = []
    for index, question in enumerate(questions):
        reasons = _find_problems(sentences, question, already_asked)
        checks.append({"index": index, "ok": not reasons, "reasons": reasons})

    valid = sum(check["ok"] for check in checks)
    return {
        "passed": valid == len(checks),
        "score": valid / len(checks),
        "checks": checks,
    }


def _find_problems(sentences, question, already_asked: set) -> list[str]:
    """Return every problem with one question. An empty list means valid.

    Adds the question's text to already_asked, so later copies are caught.
    """
    if sentences is None:
        return ["chapter_not_text"]
    problems = _find_shape_problems(question)
    if problems:
        return problems

    text = _words(question["question"])
    answer = _words(question["answer"])
    quote = _words(question["source_quote"])
    options = [_words(option) for option in question["options"]]

    for name, words in (("question", text), ("answer", answer), ("source_quote", quote)):
        if not words:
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
    return problems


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
    return problems


def _words(text: str) -> tuple[str, ...]:
    """Split text into words, ignoring case, spacing and punctuation."""
    return tuple(WORD.findall(text.casefold()))


def _sentences(chapter: str) -> set[tuple[str, ...]]:
    """Return each whole sentence of the chapter as words."""
    return {_words(part) for part in SENTENCE_BREAK.split(chapter)}


def _contains(words: tuple, wanted: tuple) -> bool:
    """True if the wanted words appear next to each other, in order."""
    size = len(wanted)
    return size > 0 and any(
        words[start:start + size] == wanted
        for start in range(len(words) - size + 1)
    )

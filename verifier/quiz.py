"""Check a quiz against the chapter it was made from.

Implements CONTRACT.md section 1 (v0). There is no network, database or LLM
here, so the same input always gives the same result.
"""

OPTION_COUNT = 4


def verify_quiz(chapter_text: str, quiz: dict) -> dict:
    """Return the pass/fail result, the score and the reasons per question."""
    questions = quiz.get("questions") if isinstance(quiz, dict) else None
    if not isinstance(questions, list) or not questions:
        return {"passed": False, "score": 0.0, "checks": []}

    checks = []
    for index, question in enumerate(questions):
        reasons = _find_problems(chapter_text, question)
        checks.append({"index": index, "ok": not reasons, "reasons": reasons})

    valid = sum(check["ok"] for check in checks)
    return {
        "passed": valid == len(checks),
        "score": valid / len(checks),
        "checks": checks,
    }


def _find_problems(chapter_text, question) -> list[str]:
    """Return every problem with one question. An empty list means valid."""
    if not isinstance(chapter_text, str):
        return ["chapter_not_text"]
    if not isinstance(question, dict):
        return ["question_not_object"]

    problems = []
    for field in ("question", "answer", "source_quote"):
        if not isinstance(question.get(field), str):
            problems.append(f"{field}_not_text")

    options = question.get("options")
    if (
        not isinstance(options, list)
        or len(options) != OPTION_COUNT
        or not all(isinstance(option, str) for option in options)
    ):
        problems.append("options_not_four_strings")

    # The checks below need text to compare, so stop if any is missing.
    if problems:
        return problems

    answer = _normalise(question["answer"])
    quote = _normalise(question["source_quote"])
    options = [_normalise(option) for option in options]

    if len(set(options)) != OPTION_COUNT:
        problems.append("duplicate_options")
    if answer not in options:
        problems.append("answer_not_in_options")
    if quote not in _normalise(chapter_text):
        problems.append("quote_not_in_chapter")
    if answer not in quote:
        problems.append("answer_not_in_quote")
    return problems


def _normalise(text: str) -> str:
    """Ignore case and repeated whitespace, as the contract requires."""
    return " ".join(text.split()).casefold()

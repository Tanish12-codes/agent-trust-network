"""Made-up answers that need no API key. They follow the chapter, so the whole
network can be tested and shown without an LLM."""

from shared.text import WORD, WRONG_OPTIONS, gap_answers, words
from verifier import verify_quiz

FACTS_PER_QUESTION = 2


def find_facts(chapter: str, question_count: int | None = None) -> list[dict]:
    """Use each sentence that can become a question as one fact, with itself as
    the evidence. Send at most twice as many as the quiz needs."""
    most = None if question_count is None else question_count * FACTS_PER_QUESTION
    return [
        {"fact": sentence, "source_quote": sentence}
        for sentence in list(gap_answers(chapter))[:most]
    ]


def write_quiz(chapter: str, facts: list[dict], question_count: int) -> dict:
    """Make fill-the-gap questions. The Researcher's facts come first. If there
    are too few, other sentences of the chapter fill the quiz."""
    answers = gap_answers(chapter)
    quoted = [words(fact["source_quote"]) for fact in facts]
    chosen = sorted(answers, key=lambda sentence: _position(words(sentence), quoted))
    vocabulary = sorted(set(words(chapter)), key=lambda word: (-len(word), word))
    questions = []
    for sentence in chosen[:question_count]:
        answer = answers[sentence]
        others = [word for word in vocabulary if word not in words(sentence)]
        questions.append({
            "question": "Fill the gap: " + _hide(answer, sentence),
            "options": sorted([answer, *others[:WRONG_OPTIONS]], key=str.casefold),
            "answer": answer,
            "source_quote": sentence,
        })
    return {"questions": questions}


def _position(sentence: tuple, quoted: list[tuple]) -> int:
    """Where a sentence comes in the facts. Unused sentences come last."""
    return quoted.index(sentence) if sentence in quoted else len(quoted)


def _hide(answer: str, sentence: str) -> str:
    """Replace every copy of the answer with a gap, whatever its capitals."""
    return WORD.sub(
        lambda found: "____" if words(found[0]) == words(answer) else found[0], sentence)


def check_quiz(chapter: str, quiz: dict) -> dict:
    """Repeat the code checks. Only an LLM can also judge if a question is useful."""
    concerns = [
        {"index": check["index"], "reason": ", ".join(check["reasons"])}
        for check in verify_quiz(chapter, quiz)["checks"] if not check["ok"]
    ]
    return {"passed": not concerns, "concerns": concerns}

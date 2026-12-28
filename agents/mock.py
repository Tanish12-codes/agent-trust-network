"""Made-up answers that need no API key. They follow the chapter, so the whole
network can be tested and shown without an LLM."""

from shared.text import WORD, split_sentences, words
from verifier import verify_quiz


def find_facts(chapter: str) -> list[dict]:
    """Use each sentence as one fact, with itself as the evidence."""
    return [
        {"fact": sentence, "source_quote": sentence}
        for sentence in split_sentences(chapter)
    ]


def write_quiz(chapter: str, facts: list[dict], question_count: int) -> dict:
    """Turn facts into fill-the-gap questions. The answer is the longest word,
    and the wrong options are words from other parts of the chapter."""
    vocabulary = sorted(set(words(chapter)), key=lambda word: (-len(word), word))
    questions = []
    for fact in facts[:question_count]:
        quote = fact["source_quote"]
        answer = max(WORD.findall(quote), key=len)
        others = [word for word in vocabulary if word not in words(quote)][:3]
        questions.append({
            "question": "Fill the gap: " + _hide(answer, quote),
            "options": sorted([answer, *others], key=str.casefold),
            "answer": answer,
            "source_quote": quote,
        })
    return {"questions": questions}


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

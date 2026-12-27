"""Made-up answers that need no API key. They follow the chapter, so the whole
network can be tested and shown without an LLM."""

import re

from shared.text import WORD, split_sentences, words
from verifier import verify_quiz

SMALL_WORD = 3  # Words this short say little about what a question is about.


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
            "question": "Fill the gap: " + re.sub(rf"\b{answer}\b", "____", quote),
            "options": sorted([answer, *others], key=str.casefold),
            "answer": answer,
            "source_quote": quote,
        })
    return {"questions": questions}


def check_quiz(chapter: str, quiz: dict) -> dict:
    """Repeat the code checks, then look for what they miss: a quote that has
    nothing to do with its question."""
    concerns = [
        {"index": check["index"], "reason": ", ".join(check["reasons"])}
        for check in verify_quiz(chapter, quiz)["checks"] if not check["ok"]
    ]
    already = {concern["index"] for concern in concerns}
    for index, question in enumerate(quiz["questions"]):
        if index not in already and not _shares_a_topic(question):
            concerns.append({
                "index": index, "reason": "The quote does not seem to answer the question"
            })
    return {"passed": not concerns, "concerns": concerns}


def _shares_a_topic(question: dict) -> bool:
    asked = {word for word in words(question["question"]) if len(word) > SMALL_WORD}
    return bool(asked & set(words(question["source_quote"])))

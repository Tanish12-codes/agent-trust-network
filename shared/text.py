"""Compare text by its words. See CONTRACT.md, section 1."""

import re

WORD = re.compile(r"[^\W_]+")
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")
WRONG_OPTIONS = 3


def words(text: str) -> tuple[str, ...]:
    """Split text into words, ignoring case, spacing and punctuation."""
    return tuple(WORD.findall(text.casefold()))


def split_sentences(chapter: str) -> list[str]:
    """Return the chapter's sentences that contain at least one word."""
    return [part.strip() for part in SENTENCE_BREAK.split(chapter) if words(part)]


def gap_answers(chapter: str) -> dict[str, str]:
    """Choose the word to hide in each sentence that can become a question.

    The network counts these before it accepts a job, and the mock agents build
    their quiz from them, so an accepted job can always be finished. The longest
    word is preferred. A sentence is skipped if:
    - it repeats an earlier one, or has an underscore, which looks like a gap
    - the rest of the chapter has too few words for the wrong options
    - every gap leaves an empty question, or one that looks like an earlier one
    """
    vocabulary = set(words(chapter))
    answers, sentences_seen, questions_seen = {}, set(), set()
    for sentence in split_sentences(chapter):
        own = words(sentence)
        other_words = len(vocabulary) - len(set(own))
        if "_" in sentence or own in sentences_seen or other_words < WRONG_OPTIONS:
            continue
        sentences_seen.add(own)
        for answer in sorted(WORD.findall(sentence), key=len, reverse=True):
            question = tuple(word for word in own if word != words(answer)[0])
            if question and question not in questions_seen:
                questions_seen.add(question)
                answers[sentence] = answer
                break
    return answers

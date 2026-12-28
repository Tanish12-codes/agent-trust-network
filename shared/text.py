"""Compare text by its words. See CONTRACT.md, section 1."""

import re
import sys
import unicodedata

# Vowel signs and accents (Unicode category M), and the two joiners. They belong
# to the letter before them, so they can continue a word but never start one.
MARKS = "".join(
    char for char in map(chr, range(sys.maxunicode + 1))
    if unicodedata.category(char).startswith("M")
) + "\u200c\u200d"
WORD = re.compile(rf"[^\W_](?:[^\W_]|[{MARKS}])*")
SENTENCE_BREAK = re.compile(r"(?<=[.!?।])\s+")
WRONG_OPTIONS = 3

# Words that say nothing about a chapter, so hiding one tests nothing.
FILLER_WORDS = frozenset("""
    a an the and or but nor so if then than as of to in on at by for from with
    into onto up down out off over under about is am are was were be been being
    has have had do does did will would can could may might must shall should
    it its this that these those there here he him his she her hers they them
    their we us our you your i me my who whom whose which what when where why how
    not no yes all any each every some very too also just only
""".split())


def fold(text: str) -> str:
    """Write text in one standard way, so equal words compare as equal."""
    return unicodedata.normalize("NFC", text.casefold())


def words(text: str) -> tuple[str, ...]:
    """Split text into words, ignoring case, spacing and punctuation."""
    return tuple(WORD.findall(fold(text)))


def split_sentences(chapter: str) -> list[str]:
    """Return the chapter's sentences that contain at least one word."""
    return [part.strip() for part in SENTENCE_BREAK.split(chapter) if words(part)]


def gap_answers(chapter: str) -> dict[str, str]:
    """Choose the word to hide in each sentence that can become a question.

    The network counts these before it accepts a job, and the mock agents build
    their quiz from them, so an accepted job can always be finished. The longest
    word is preferred, and filler words are never used. A sentence is skipped if:
    - it repeats an earlier one, or has an underscore, which looks like a gap
    - the rest of the chapter has too few words for the wrong options
    - it has only filler words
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
            hidden = words(answer)[0]
            question = tuple(word for word in own if word != hidden)
            if question and question not in questions_seen and hidden not in FILLER_WORDS:
                questions_seen.add(question)
                answers[sentence] = answer
                break
    return answers

"""Compare text by its words. See CONTRACT.md, section 1."""

import re

WORD = re.compile(r"[^\W_]+")
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")


def words(text: str) -> tuple[str, ...]:
    """Split text into words, ignoring case, spacing and punctuation."""
    return tuple(WORD.findall(text.casefold()))


def split_sentences(chapter: str) -> list[str]:
    """Return the chapter's sentences that contain at least one word."""
    return [part.strip() for part in SENTENCE_BREAK.split(chapter) if words(part)]

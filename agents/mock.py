"""Made-up answers that need no API key. They follow the chapter, so the whole
network can be tested and shown without an LLM."""

from shared.text import split_sentences


def find_facts(chapter: str) -> list[dict]:
    """Use each sentence as one fact, with itself as the evidence."""
    return [
        {"fact": sentence, "source_quote": sentence}
        for sentence in split_sentences(chapter)
    ]

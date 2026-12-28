"""Honest agents must be able to finish every job that the network accepts."""

import asyncio

import pytest
from team import CHAPTER, Team

from agents import mock
from agents.work import Worker
from shared.text import split_sentences
from verifier import verify_quiz

HINDI = " ".join(
    f"गाँव {n} के लोग नदी {n} के पास मिलकर सुंदर बगीचे में आम के पेड़ {n} लगाते हैं और गीत गाते हैं."
    for n in range(1, 200)
)[:9000].rsplit(".", 1)[0] + "."


@pytest.mark.parametrize("chapter, question_count", [
    ("Mira plants beans in the north field.", 1),  # No other words for wrong options.
    ("Mira plants beans. " * 5 + "Tomas grows yellow corn beside rivers.", 3),
    ("Mira plants. Tomas sold.", 1),  # Only two other words.
    ("Dog. Cat. Cow. Pig. Hen.", 1),  # The gap would be the whole question.
])
def test_a_chapter_too_small_for_the_quiz_is_refused(new_job, chapter, question_count):
    reply = new_job(chapter=chapter, question_count=question_count)
    assert reply.status_code == 400
    error = reply.json()["error"]
    assert error["code"] == "malformed" and "supports" in error["message"]


@pytest.mark.parametrize("chapter, question_count", [
    ("I am a b. We go to c. He is at d.", 3),  # Very short words.
    ("Lions sat here. Tigers sat here. Zebras sat here. Camels sat here.", 4),  # Gaps look the same.
    ("Mira plants beans. " * 5 + "Tomas grows yellow corn beside rivers.", 2),
    ("The file old_barn_map is lost. " + CHAPTER, 10),  # Underscores look like gaps.
    (CHAPTER, 10),
    (HINDI, 10),
])
def test_an_accepted_chapter_can_always_become_a_quiz(new_job, chapter, question_count):
    assert new_job(chapter=chapter, question_count=question_count).status_code == 201
    facts = mock.find_facts(chapter, question_count)
    assert 0 < len(facts) <= 2 * question_count
    quiz = mock.write_quiz(chapter, facts, question_count)
    assert len(quiz["questions"]) == question_count
    assert verify_quiz(chapter, quiz)["passed"] is True


def test_the_writer_fills_up_from_the_chapter_if_facts_are_missing():
    [first, second, *_] = split_sentences(CHAPTER)
    facts = [{"fact": "Same fact twice", "source_quote": second}] * 2
    quiz = mock.write_quiz(CHAPTER, facts, 3)
    assert quiz["questions"][0]["source_quote"] == second
    assert quiz["questions"][1]["source_quote"] == first
    assert verify_quiz(CHAPTER, quiz)["passed"] is True


def test_an_llm_cannot_send_too_many_facts():
    class Chatty:
        async def ask(self, instructions, data, schema):
            return {"facts": [{"fact": s, "source_quote": s} for s in split_sentences(CHAPTER)]}

    result, mode, _ = asyncio.run(Worker(Chatty()).find_facts(CHAPTER, 2))
    assert (mode, len(result["facts"])) == ("llm", 4)


@pytest.mark.parametrize("sentence_letters", [90, 440])
def test_a_long_hindi_chapter_fits_in_the_message_limit(
    http, join, new_job, sentence_letters
):
    """Longer sentences are the harder case, because every fact is larger."""
    sentences = split_sentences(HINDI)
    group = max(1, sentence_letters // len(sentences[0]))
    chapter = " ".join(
        " ".join(s.rstrip(".") for s in sentences[i:i + group]) + "."
        for i in range(0, len(sentences), group)
    )
    assert 8800 <= len(chapter) <= 9000

    team = Team(http, join, new_job, writers=0)
    writer = join("Writer-1")
    team.writers[writer.agent_id] = writer
    team.job_id = new_job(chapter=chapter, question_count=10).json()["job_id"]
    reply = team.finish(team.researcher, {"facts": mock.find_facts(chapter, 10)})
    assert reply.status_code == 200, reply.text
    _, reply = team.write(mock.write_quiz(chapter, mock.find_facts(chapter, 10), 10))
    assert reply.status_code == 200, reply.text
    team.check({"passed": True, "concerns": []})
    assert team.job()["state"] == "completed"

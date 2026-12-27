"""The verifier follows every rule in CONTRACT.md section 1 (v0)."""

import copy

import pytest

from verifier import verify_quiz

CHAPTER = """The village of Oru built its first windmill in 1912.
Mira planted beans and Tomas planted corn beside the river."""

GOOD = {
    "question": "When did Oru build its first windmill?",
    "options": ["1890", "1912", "1925", "1940"],
    "answer": "1912",
    "source_quote": "built its first windmill in 1912",
}


def changed(**fields):
    """Return a copy of the good question with some fields replaced."""
    return {**copy.deepcopy(GOOD), **fields}


def reasons_for(question):
    result = verify_quiz(CHAPTER, {"questions": [question]})
    assert result["passed"] is False
    assert result["score"] == 0.0
    assert result["checks"][0]["ok"] is False
    return result["checks"][0]["reasons"]


def test_good_quiz_passes():
    assert verify_quiz(CHAPTER, {"questions": [GOOD]}) == {
        "passed": True,
        "score": 1.0,
        "checks": [{"index": 0, "ok": True, "reasons": []}],
    }


def test_case_and_repeated_whitespace_are_ignored():
    question = changed(source_quote="BUILT its  first\nwindmill in 1912")
    assert verify_quiz(CHAPTER, {"questions": [question]})["passed"] is True


def test_score_is_the_share_of_valid_questions():
    bad = changed(source_quote="built its first windmill in 1890")
    result = verify_quiz(CHAPTER, {"questions": [GOOD, bad, GOOD, GOOD]})
    assert result["passed"] is False
    assert result["score"] == 0.75
    assert [c["index"] for c in result["checks"]] == [0, 1, 2, 3]
    assert [c["ok"] for c in result["checks"]] == [True, False, True, True]


def test_made_up_quote_fails():
    question = changed(source_quote="the king opened a windmill in 1912")
    assert reasons_for(question) == ["quote_not_in_chapter"]


def test_answer_missing_from_quote_fails():
    question = changed(source_quote="built its first windmill")
    assert reasons_for(question) == ["answer_not_in_quote"]


def test_answer_missing_from_options_fails():
    question = changed(options=["1890", "1900", "1925", "1940"])
    assert reasons_for(question) == ["answer_not_in_options"]


@pytest.mark.parametrize("copy_of_1912", ["1912", " 1912  "])
def test_duplicate_options_fail(copy_of_1912):
    question = changed(options=["1912", copy_of_1912, "1925", "1940"])
    assert reasons_for(question) == ["duplicate_options"]


def test_options_differing_only_by_case_are_duplicates():
    question = changed(
        options=["Mira", "MIRA", "Tomas", "Oru"],
        answer="Mira",
        source_quote="Mira planted beans",
    )
    assert reasons_for(question) == ["duplicate_options"]


def test_every_problem_is_reported():
    question = changed(
        options=["a", "a", "b", "c"], answer="z", source_quote="not there"
    )
    assert reasons_for(question) == [
        "duplicate_options",
        "answer_not_in_options",
        "quote_not_in_chapter",
        "answer_not_in_quote",
    ]


@pytest.mark.parametrize(
    "quiz",
    [
        {"questions": []},
        {},
        {"questions": None},
        {"questions": "text"},
        {"questions": {"0": GOOD}},
        None,
        [],
        "quiz",
        7,
    ],
)
def test_empty_or_malformed_quiz_fails_without_an_exception(quiz):
    assert verify_quiz(CHAPTER, quiz) == {
        "passed": False,
        "score": 0.0,
        "checks": [],
    }


@pytest.mark.parametrize("question", [None, "text", 7, [], [GOOD]])
def test_question_that_is_not_an_object_fails(question):
    assert reasons_for(question) == ["question_not_object"]


@pytest.mark.parametrize("field", ["question", "answer", "source_quote"])
@pytest.mark.parametrize("value", [None, 1912, ["1912"], {"text": "1912"}])
def test_text_field_with_the_wrong_type_fails(field, value):
    assert reasons_for(changed(**{field: value})) == [f"{field}_not_text"]


@pytest.mark.parametrize(
    "options",
    [
        None,
        "1912",
        [],
        ["1890", "1912", "1925"],
        ["1890", "1912", "1925", "1940", "1950"],
        ["1890", "1912", "1925", 1940],
        ["1890", "1912", "1925", ["1940"]],
    ],
)
def test_malformed_options_fail(options):
    assert reasons_for(changed(options=options)) == ["options_not_four_strings"]


def test_missing_fields_fail():
    assert reasons_for({}) == [
        "question_not_text",
        "answer_not_text",
        "source_quote_not_text",
        "options_not_four_strings",
    ]


@pytest.mark.parametrize("chapter", [None, 7, ["text"], b"text"])
def test_malformed_chapter_fails_without_an_exception(chapter):
    result = verify_quiz(chapter, {"questions": [GOOD]})
    assert result["passed"] is False
    assert result["checks"][0]["reasons"] == ["chapter_not_text"]


def test_input_is_not_changed():
    quiz = {"questions": [copy.deepcopy(GOOD)]}
    before = copy.deepcopy(quiz)
    verify_quiz(CHAPTER, quiz)
    assert quiz == before

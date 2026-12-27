"""The verifier follows every rule in CONTRACT.md section 1 (v1)."""

import copy

import pytest

from verifier import verify_quiz

CHAPTER = """The village of Oru built its first windmill in 1912.
Mira planted beans. Tomas planted corn beside the river! The old_mill
closed in part."""

GOOD = {
    "question": "When did Oru build its first windmill?",
    "options": ["1890", "1912", "1925", "1940"],
    "answer": "1912",
    "source_quote": "The village of Oru built its first windmill in 1912.",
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


def test_case_spacing_and_punctuation_are_ignored():
    question = changed(
        source_quote="the VILLAGE of  Oru\nbuilt its first windmill, in 1912"
    )
    assert verify_quiz(CHAPTER, {"questions": [question]})["passed"] is True


def test_score_is_the_share_of_valid_questions():
    bad = changed(question="Which year?", source_quote="It was built in 1912.")
    others = [changed(question=f"Question {n}?") for n in (1, 2)]
    result = verify_quiz(CHAPTER, {"questions": [GOOD, bad, *others]})
    assert result["passed"] is False
    assert result["score"] == 0.75
    assert [c["index"] for c in result["checks"]] == [0, 1, 2, 3]
    assert [c["ok"] for c in result["checks"]] == [True, False, True, True]


def test_made_up_quote_fails():
    question = changed(source_quote="The king opened a windmill in 1912.")
    assert reasons_for(question) == ["quote_not_a_chapter_sentence"]


def test_answer_missing_from_quote_fails():
    question = changed(source_quote="Mira planted beans.")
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
        source_quote="Mira planted beans.",
    )
    assert reasons_for(question) == ["duplicate_options"]


def test_options_differing_only_by_punctuation_are_duplicates():
    question = changed(options=["1912", "1912!", "1925", "1940"])
    assert reasons_for(question) == ["duplicate_options"]


@pytest.mark.parametrize(
    "quote",
    [
        "built its first windmill in 1912",  # Part of a sentence.
        CHAPTER,  # Every sentence.
        "The village of Oru built its first windmill in 1912. Mira planted beans.",
    ],
)
def test_quote_must_be_exactly_one_whole_sentence(quote):
    question = changed(source_quote=quote)
    assert reasons_for(question) == ["quote_not_a_chapter_sentence"]


def test_last_sentence_and_underscores_are_read_correctly():
    question = changed(
        options=["mill", "barn", "shop", "school"],
        answer="mill",
        source_quote="The old mill closed in part",
    )
    assert verify_quiz(CHAPTER, {"questions": [question]})["passed"] is True


def test_other_option_in_quote_fails():
    question = changed(options=["Oru", "1912", "1925", "1940"])
    assert reasons_for(question) == ["other_option_in_quote"]


def test_answer_must_match_whole_words():
    question = changed(
        options=["art", "music", "sport", "trade"],
        answer="art",
        source_quote="The old mill closed in part.",
    )
    assert reasons_for(question) == ["answer_not_in_quote"]


@pytest.mark.parametrize("blank", ["", "  ", "?!", "_"])
@pytest.mark.parametrize("field", ["question", "answer", "source_quote"])
def test_blank_field_fails(field, blank):
    assert f"{field}_blank" in reasons_for(changed(**{field: blank}))


def test_blank_option_fails():
    question = changed(options=["1890", "1912", "1925", "-"])
    assert reasons_for(question) == ["option_blank"]


def test_first_copy_of_a_repeated_question_counts():
    copy_of_good = changed(question="when did ORU build its first windmill")
    result = verify_quiz(CHAPTER, {"questions": [GOOD, copy_of_good]})
    assert result["score"] == 0.5
    assert result["checks"][1]["reasons"] == ["repeated_question"]


def test_every_problem_is_reported():
    question = changed(
        options=["a", "a", "b", "c"], answer="z", source_quote="not there"
    )
    assert reasons_for(question) == [
        "duplicate_options",
        "answer_not_in_options",
        "quote_not_a_chapter_sentence",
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

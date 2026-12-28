"""The verifier follows every rule in CONTRACT.md section 1 (v1)."""

import copy
import tracemalloc

import pytest

from verifier import verify_quiz

# Wrong options must use words of the chapter, so these sentences supply them.
OPTION_WORDS = """Farms grew rice, wheat and peas. The barn, the shop and the school
taught art, music, sport and trade. Others came in 1890, 1900, 1925 and 1940. """
CHAPTER = f"""The village of Oru built its first windmill in 1912.
Mira planted beans. Tomas planted corn beside the river! {OPTION_WORDS}The old_mill
closed in part."""

GOOD = {
    "question": "Fill the gap: The village of Oru built its first windmill in ____.",
    "options": ["1890", "1912", "1925", "1940"],
    "answer": "1912",
    "source_quote": "The village of Oru built its first windmill in 1912.",
}


def changed(**fields):
    """Return a copy of the good question with some fields replaced."""
    return {**copy.deepcopy(GOOD), **fields}


def gap(quote, answer):
    """Make the question that follows the form for this quote and answer."""
    return "Fill the gap: " + quote.replace(answer, "____")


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
    bad = changed(
        question="Fill the gap: It was built in ____.", source_quote="It was built in 1912."
    )
    others = [
        changed(question=gap(quote, answer), source_quote=quote, answer=answer,
                options=[answer, "rice", "wheat", "peas"])
        for quote, answer in (
            ("Mira planted beans.", "beans"),
            ("Tomas planted corn beside the river!", "corn"),
        )
    ]
    result = verify_quiz(CHAPTER, {"questions": [GOOD, bad, *others]})
    assert result["passed"] is False
    assert result["score"] == 0.75
    assert [c["index"] for c in result["checks"]] == [0, 1, 2, 3]
    assert [c["ok"] for c in result["checks"]] == [True, False, True, True]


def test_made_up_quote_fails():
    quote = "The king opened a windmill in 1912."
    question = changed(question=gap(quote, "1912"), source_quote=quote)
    assert reasons_for(question) == ["quote_not_a_chapter_sentence"]


def test_answer_missing_from_quote_fails():
    question = changed(
        question="Fill the gap: Mira planted ____.", source_quote="Mira planted beans."
    )
    # A gap filled with a missing answer can never give the quote back.
    assert reasons_for(question) == [
        "answer_not_in_quote", "filled_gap_is_not_the_quote"
    ]


def test_answer_missing_from_options_fails():
    question = changed(options=["1890", "1900", "1925", "1940"])
    assert reasons_for(question) == ["answer_not_in_options"]


@pytest.mark.parametrize("copy_of_1912", ["1912", " 1912  "])
def test_duplicate_options_fail(copy_of_1912):
    question = changed(options=["1912", copy_of_1912, "1925", "1940"])
    assert reasons_for(question) == ["duplicate_options"]


def test_options_differing_only_by_case_are_duplicates():
    question = changed(
        question="Fill the gap: ____ planted beans.",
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
        CHAPTER.replace(OPTION_WORDS, ""),  # Every sentence without another option.
        "The village of Oru built its first windmill in 1912. Mira planted beans.",
    ],
)
def test_quote_must_be_exactly_one_whole_sentence(quote):
    question = changed(question=gap(quote, "1912"), source_quote=quote)
    assert reasons_for(question) == ["quote_not_a_chapter_sentence"]


def test_last_sentence_and_underscores_are_read_correctly():
    question = changed(
        question="Fill the gap: The old ____ closed in part.",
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
        question="Fill the gap: The old mill closed in p____.",
        options=["art", "music", "sport", "trade"],
        answer="art",
        source_quote="The old mill closed in part.",
    )
    assert reasons_for(question) == [
        "answer_not_in_quote", "filled_gap_is_not_the_quote"
    ]


@pytest.mark.parametrize("blank", ["", "  ", "?!", "_"])
@pytest.mark.parametrize("field", ["question", "answer", "source_quote"])
def test_blank_field_fails(field, blank):
    assert f"{field}_blank" in reasons_for(changed(**{field: blank}))


def test_blank_option_fails():
    question = changed(options=["1890", "1912", "1925", "-"])
    assert reasons_for(question) == ["option_blank"]


def test_first_copy_of_a_repeated_question_counts():
    copy_of_good = changed(question="Fill the gap: the village of ORU built its first windmill in ____")
    result = verify_quiz(CHAPTER, {"questions": [GOOD, copy_of_good]})
    assert result["score"] == 0.5
    assert result["checks"][1]["reasons"] == ["repeated_question"]


def test_every_problem_is_reported():
    question = changed(
        options=["barn", "barn", "shop", "school"], answer="z", source_quote="not there"
    )
    assert reasons_for(question) == [
        "duplicate_options",
        "answer_not_in_options",
        "quote_not_a_chapter_sentence",
        "answer_not_in_quote",
        "filled_gap_is_not_the_quote",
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


# Rule 7: every question fills a gap in its own quote.

def beans(question, answer="beans"):
    """A question about "Mira planted beans." that is valid apart from its text."""
    return changed(
        question=question, answer=answer, options=[answer, "rice", "wheat", "peas"],
        source_quote="Mira planted beans.",
    )


@pytest.mark.parametrize("text", [
    "What did Mira plant?",
    "Mira planted ____.",
    "fill the gap: Mira planted ____.",
    "Fill the gap:Mira planted ____.",
    " Fill the gap: Mira planted ____.",
    "Which is right? Fill the gap: Mira planted ____.",
    "Fill the gap: Mira planted beans.",
    "Fill the gap: Mira planted ___.",
    "Fill the gap: Mira planted _____.",
    "Fill the gap: Mira planted ...",
])
def test_wrong_start_or_no_gap_fails(text):
    assert reasons_for(beans(text)) == ["not_fill_the_gap"]


@pytest.mark.parametrize("text", [
    "Fill the gap: Mira planted ____s.",  # Text replacement would give "beans".
    "Fill the gap: Mira planted b____.",
])
def test_gap_inside_a_word_fails(text):
    answer = "bean" if text.endswith("s.") else "eans"
    assert "filled_gap_is_not_the_quote" in reasons_for(beans(text, answer))


@pytest.mark.parametrize("text", [
    "Fill the gap: ____",
    "Fill the gap: Mira never planted ____.",
    "Fill the gap: Tomas planted ____.",
    "Fill the gap: planted Mira ____.",
    "Fill the gap: Mira planted ____ ____.",
    "Fill the gap: Mira planted ____. Is that true?",
])
def test_filled_gap_must_give_exactly_the_quote(text):
    assert reasons_for(beans(text)) == ["filled_gap_is_not_the_quote"]


def test_every_occurrence_of_the_answer_must_be_a_gap():
    quote = "Rain fell on the hill and rain fell on the river."
    chapter = quote + " Snow, hail and sleet came later."
    question = {
        "question": "Fill the gap: ____ fell on the hill and ____ fell on the river.",
        "options": ["Rain", "Snow", "Hail", "Sleet"],
        "answer": "Rain",
        "source_quote": quote,
    }
    assert verify_quiz(chapter, {"questions": [question]})["passed"] is True
    question["question"] = "Fill the gap: ____ fell on the hill and rain fell on the river."
    checks = verify_quiz(chapter, {"questions": [question]})["checks"]
    assert checks[0]["reasons"] == ["answer_visible_in_question"]


def test_answer_with_several_words_fills_one_gap():
    question = beans("Fill the gap: Mira ____.", "planted beans")
    assert verify_quiz(CHAPTER, {"questions": [question]})["passed"] is True


def test_the_words_fill_the_gap_do_not_count_as_showing_the_answer():
    quote = "They crossed the gap at noon."
    chapter = quote + " The river, the field and the road were empty."
    question = {
        "question": "Fill the gap: They crossed the ____ at noon.",
        "options": ["gap", "river", "field", "road"],
        "answer": "gap",
        "source_quote": quote,
    }
    assert verify_quiz(chapter, {"questions": [question]})["passed"] is True


def test_a_huge_number_of_gaps_does_not_build_a_huge_text():
    """Filled in full, this question would have 100 million words."""
    question = beans("Fill the gap: " + "____ " * 50_000, "bean " * 2_000)
    tracemalloc.start()
    reasons = reasons_for(question)
    most_memory = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert "filled_gap_is_not_the_quote" in reasons
    assert most_memory < 50_000_000

"""LLM calls: both request formats, every fallback, and cancelling mid-call.

No test calls a real provider. A fake transport answers instead.
"""

import asyncio
import json

import httpx
import pytest
from team import CHAPTER, GOOD_QUIZ

from agents import llm as llm_module
from agents.llm import LLM, LLMUnavailable, load_llm
from agents.work import Worker
from verifier import verify_quiz

SECRET = "secret-test-key"
SCHEMA = {"type": "object"}
SENTENCE = "Oru keeps bees behind the schoolhouse."


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(llm_module, "RETRY_SECONDS", 0)


def answer_as(provider, value):
    text = value if isinstance(value, str) else json.dumps(value)
    if provider == "gemini":
        return httpx.Response(200, json={"candidates": [
            {"content": {"parts": [{"text": "Hmm", "thought": True}, {"text": text}]}}]})
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def run(action, handler, provider="groq"):
    """Run action(llm) with a provider that answers through handler."""
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await action(LLM(provider, SECRET, "test-model", http))
    return asyncio.run(go())


@pytest.mark.parametrize("provider", ["gemini", "groq"])
def test_both_providers_are_asked_for_json(provider):
    seen = []

    def handler(request):
        seen.append(request)
        return answer_as(provider, {"facts": []})

    reply = run(lambda llm: llm.ask("Do it", {"chapter": "x"}, SCHEMA), handler, provider)
    assert reply == {"facts": []}
    [request] = seen
    assert SECRET not in str(request.url)
    assert SECRET in " ".join(request.headers.values())
    body = json.loads(request.content)
    if provider == "gemini":
        assert body["generationConfig"]["responseJsonSchema"] == SCHEMA
        assert request.url.path.endswith("/test-model:generateContent")
    else:
        assert body["response_format"]["json_schema"]["schema"] == SCHEMA


def fail_to_connect(request):
    raise httpx.ConnectError(f"failed with {SECRET}")


@pytest.mark.parametrize("handler, reason", [
    (lambda _: httpx.Response(429), "rate limit"),
    (lambda _: httpx.Response(401, text=f"bad key {SECRET}"), "HTTP 401"),
    (lambda _: httpx.Response(200, text="oops"), "not readable"),
    (lambda _: httpx.Response(200, json={"choices": []}), "not readable"),
    (lambda _: answer_as("groq", "not json"), "not readable"),
    (lambda _: answer_as("groq", []), "agreed form"),
    (fail_to_connect, "connection problem"),
])
def test_every_problem_falls_back_to_mock_and_hides_the_key(handler, reason):
    result, mode, why = run(lambda llm: Worker(llm).write_quiz(
        CHAPTER, [{"fact": SENTENCE, "source_quote": SENTENCE}], 1), handler)
    assert (mode, verify_quiz(CHAPTER, result)["passed"]) == ("mock", True)
    assert reason in why and SECRET not in why


def answers_in_turn(*replies):
    waiting = list(replies)
    return lambda _: waiting.pop(0)


@pytest.mark.parametrize("problem", [
    httpx.Response(429, headers={"retry-after": "0"}), httpx.Response(400),
    httpx.Response(503, headers={"retry-after": "Mon, 28 Dec 2026 09:00:00 GMT"}),
])
def test_a_passing_problem_is_tried_again(problem):
    good = answer_as("groq", {"facts": []})
    handler = answers_in_turn(problem, problem, good)
    assert run(lambda llm: llm.ask("Do it", {}, SCHEMA), handler) == {"facts": []}


def test_a_wrong_key_is_not_tried_again():
    with pytest.raises(LLMUnavailable, match="HTTP 401"):
        run(lambda llm: llm.ask("Do it", {}, SCHEMA), answers_in_turn(httpx.Response(401)))


def test_a_long_wait_falls_back_in_time(monkeypatch):
    monkeypatch.setattr(llm_module, "CALL_SECONDS", 0.05)
    _, mode, why = run(lambda llm: Worker(llm).find_facts(CHAPTER, 2),
                       lambda _: httpx.Response(429, headers={"retry-after": "30"}))
    assert mode == "mock" and "no answer" in why


def test_a_slow_answer_falls_back(monkeypatch):
    monkeypatch.setattr(llm_module, "CALL_SECONDS", 0.05)

    async def handler(_):
        await asyncio.sleep(5)

    _, mode, why = run(lambda llm: Worker(llm).find_facts(CHAPTER, 2), handler)
    assert mode == "mock" and "no answer" in why


def test_only_facts_with_real_quotes_are_kept():
    facts = [{"fact": "Bees", "source_quote": SENTENCE},
             {"fact": "Made up", "source_quote": "Oru keeps goats."}, "junk"]
    result, mode, _ = run(lambda llm: Worker(llm).find_facts(CHAPTER, 2),
                          lambda _: answer_as("groq", {"facts": facts}))
    assert (mode, result) == ("llm", {"facts": facts[:1]})


def test_only_questions_that_pass_the_checks_are_kept():
    bad = {**GOOD_QUIZ["questions"][0], "source_quote": "Corn is blue."}
    offered = {"questions": [bad, *GOOD_QUIZ["questions"]]}
    result, mode, _ = run(lambda llm: Worker(llm).write_quiz(CHAPTER, [], 2),
                          lambda _: answer_as("groq", offered))
    assert (mode, result) == ("llm", GOOD_QUIZ)


def test_a_quiz_with_too_few_good_questions_falls_back():
    facts = [{"fact": q["source_quote"], "source_quote": q["source_quote"]}
             for q in GOOD_QUIZ["questions"]]
    _, mode, why = run(lambda llm: Worker(llm).write_quiz(CHAPTER, facts, 2),
                       lambda _: answer_as("groq", {"questions": GOOD_QUIZ["questions"][:1]}))
    assert mode == "mock" and "only 1 of 2" in why


def test_the_llm_can_add_concerns_but_not_remove_the_codes_own():
    bad_quiz = {"questions": [{**GOOD_QUIZ["questions"][0], "source_quote": "No."}]}
    opinion, mode, _ = run(lambda llm: Worker(llm).check_quiz(CHAPTER, bad_quiz),
                           lambda _: answer_as("groq", {"concerns": []}))
    assert (mode, opinion["passed"]) == ("llm", False)

    found = [{"index": 1, "reason": "Unclear"}, {"index": 9, "reason": "No such question"}]
    opinion, _, _ = run(lambda llm: Worker(llm).check_quiz(CHAPTER, GOOD_QUIZ),
                        lambda _: answer_as("groq", {"concerns": found}))
    assert opinion == {"passed": False, "concerns": found[:1]}


def test_cancelling_the_work_cancels_the_running_call():
    ended = []

    async def handler(_):
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            ended.append("cancelled")
            raise

    async def start_then_cancel(llm):
        work = asyncio.create_task(Worker(llm).find_facts(CHAPTER, 2))
        await asyncio.sleep(0.05)
        work.cancel()
        with pytest.raises(asyncio.CancelledError):
            await work

    run(start_then_cancel, handler)
    assert ended == ["cancelled"]


def test_settings_choose_the_provider(monkeypatch):
    for name in ("ATN_LLM", "ATN_LLM_MODEL", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert load_llm(None) == (None, "uses mock mode")
    monkeypatch.setenv("ATN_LLM", "groq")
    llm, note = load_llm(None)
    assert llm is None and "GROQ_API_KEY is not set" in note
    monkeypatch.setenv("GROQ_API_KEY", SECRET)
    llm, note = load_llm(None)
    assert isinstance(llm, LLM) and SECRET not in note
    monkeypatch.setenv("ATN_LLM", "other")
    with pytest.raises(SystemExit):
        load_llm(None)


def test_unavailable_is_the_only_error_callers_must_handle():
    with pytest.raises(LLMUnavailable):
        run(lambda llm: llm.ask("Do it", {}, SCHEMA), lambda _: httpx.Response(500))

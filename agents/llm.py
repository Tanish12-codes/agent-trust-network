"""Calls to a real LLM over plain HTTP. Any problem raises LLMUnavailable, and
the caller falls back to mock mode."""

import asyncio
import json
import os

import httpx

DEFAULT_MODELS = {"gemini": "gemini-helium", "groq": "openai/gpt-oss-20b"}
KEY_NAMES = {"gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY"}

# For one answer, including every retry. It is well under the network's 60 second
# task limit, so there is time to fall back.
CALL_SECONDS = 40
MOST_TRIES = 3
RETRY_SECONDS = 1  # Used when the provider does not say how long to wait.


class LLMUnavailable(Exception):
    """The LLM gave no usable answer. The message is safe to log."""


class LLM:
    def __init__(self, provider: str, api_key: str, model: str, http: httpx.AsyncClient):
        self._provider = provider
        self._api_key = api_key
        self._model = model
        self._http = http

    async def ask(self, instructions: str, data: dict, schema: dict) -> dict:
        """Send the instructions and data, and return the JSON answer."""
        build = _gemini_request if self._provider == "gemini" else _groq_request
        url, headers, body = build(self._api_key, self._model, instructions, data, schema)
        try:
            async with asyncio.timeout(CALL_SECONDS):
                reply = await self._post(url, headers, body)
        except TimeoutError:
            raise LLMUnavailable(f"no answer in {CALL_SECONDS} seconds") from None
        except httpx.HTTPError as error:
            raise LLMUnavailable(f"connection problem ({type(error).__name__})") from None
        if reply.status_code == 429:
            raise LLMUnavailable("the rate limit was reached")
        if not reply.is_success:
            # The reply's text is left out, in case it repeats part of the key.
            raise LLMUnavailable(f"the provider answered HTTP {reply.status_code}")
        try:
            answer = json.loads(_read_text(self._provider, reply.json()))
        except (ValueError, KeyError, IndexError, TypeError):
            raise LLMUnavailable("the answer was not readable") from None
        if not isinstance(answer, dict):
            raise LLMUnavailable("the answer was not in the agreed form")
        return answer


    async def _post(self, url: str, headers: dict, body: dict) -> httpx.Response:
        """Send the request, and try again after a problem that may pass.

        Free plans often reach a limit for a few seconds, and models sometimes
        break the requested form, which Groq reports as HTTP 400.
        """
        for tries_left in reversed(range(MOST_TRIES)):
            reply = await self._http.post(url, headers=headers, json=body, timeout=None)
            may_pass = reply.status_code in (400, 429) or reply.status_code >= 500
            if not may_pass or not tries_left:
                break
            await asyncio.sleep(_seconds_to_wait(reply))
        return reply


def _seconds_to_wait(reply: httpx.Response) -> float:
    try:
        return max(0.0, float(reply.headers.get("retry-after", RETRY_SECONDS)))
    except ValueError:  # The header may also hold a date.
        return RETRY_SECONDS


def load_llm(http: httpx.AsyncClient) -> tuple[LLM | None, str]:
    """Read the settings. Return the LLM, or None for mock mode, and why."""
    provider = os.environ.get("ATN_LLM", "mock").strip().lower() or "mock"
    if provider == "mock":
        return None, "uses mock mode"
    if provider not in DEFAULT_MODELS:
        raise SystemExit("ATN_LLM must be mock, gemini or groq")
    api_key = os.environ.get(KEY_NAMES[provider], "").strip()
    if not api_key:
        return None, f"uses mock mode, because {KEY_NAMES[provider]} is not set"
    model = os.environ.get("ATN_LLM_MODEL", "").strip() or DEFAULT_MODELS[provider]
    return LLM(provider, api_key, model, http), f"uses {provider} with {model}"


def _gemini_request(api_key, model, instructions, data, schema):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    return url, {"x-goog-api-key": api_key}, {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(data)}]}],
        "generationConfig": {
            "responseMimeType": "application/json", "responseJsonSchema": schema,
        },
    }


def _groq_request(api_key, model, instructions, data, schema):
    url = "https://api.groq.com/openai/v1/chat/completions"
    # These models think before answering, which uses up most of a free plan's
    # tokens. The work here is simple, so a little thinking is enough.
    thinking = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}
    return url, {"Authorization": f"Bearer {api_key}"}, {
        "model": model, **thinking,
        "messages": [{"role": "system", "content": instructions},
                     {"role": "user", "content": json.dumps(data)}],
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "answer", "strict": True, "schema": schema}},
    }


def _read_text(provider: str, reply: dict) -> str:
    if provider == "gemini":
        parts = reply["candidates"][0]["content"]["parts"]
        return "".join(part["text"] for part in parts if not part.get("thought"))
    return reply["choices"][0]["message"]["content"]

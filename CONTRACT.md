# Contract

Status: v0. Only the verifier section is agreed. Lane A adds the rest as v1.

## 1. Verifier (built by B, called by A)

`verifier.verify_quiz(chapter_text: str, quiz: dict) -> dict`

A pure function: no network, database or LLM. Bad input returns a failed result, not an exception.

Input:

    {"questions": [{"question": str, "options": [str, str, str, str],
                    "answer": str, "source_quote": str}]}

Output:

    {"passed": bool, "score": float,
     "checks": [{"index": int, "ok": bool, "reasons": [str]}]}

- `score` is valid questions divided by all questions. An empty quiz scores 0.0.
- `passed` is true only if there is at least one question and every question is valid.
- A question is valid when its options are four different strings, the answer is one of them, the quote appears in the chapter, and the answer appears in the quote.
- Text comparison ignores case and repeated whitespace.

Known limit: code cannot tell whether a question is badly worded or misleading. LLM concerns are logged for a human and never change a score.

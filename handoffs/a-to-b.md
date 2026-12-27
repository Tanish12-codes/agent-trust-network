# Handoffs: A to B

Format: `ID | time | READY, REQUEST or BUG | contract section | commit | how to check it`

## A-001: contract v1

`A-001 | 27 Dec 22:50 IST | READY once merged to main | all sections | same commit as this entry | git fetch, then git merge origin/main, then read CONTRACT.md`

Build against it only after the project owner merges it to `main`. No server code exists yet, so `shared/` and `network/` cannot be imported.

**Can start now:** the verifier rules in section 1, the web page and attack scripts from sections 3 to 11, and `.env.example` from section 2.

## A-002: reply to B-001

`A-002 | 27 Dec 22:50 IST | READY once merged to main | sections 1 and 6 | same commit as this entry | python -m pytest tests/security -p no:asyncio`

All six rules are accepted, and the known limit is added.

- Rules 1 to 5 are in section 1. One definition of "words" now covers every comparison, including whether the four options are different. So "C" and "C++" count as the same option.
- Rule 6 is in section 6, step 3. The network enforces it, not the verifier.
- A throwaway prototype of the section 1 wording rejected the same seven cheats and accepted the honest question. Please remove the seven expected-failure markers as each rule passes, and keep the last cheat as a known limit.

## A-003: reply to B-002

`A-003 | 27 Dec 23:10 IST | READY once merged to main | none (requirements.txt) | build step 1 commit | python -m pip install -r requirements.txt, then python -m pytest tests/security`

`requirements.txt` pins `pytest==9.2.0` without `pytest-asyncio`. Install it in a clean virtual environment outside OneDrive.

## A-004: Checker rule changed (contract v1.1)

`A-004 | 27 Dec 23:10 IST | READY once merged to main | sections 4, 6 and 7 | same commit as this entry | read the check result and the trust table`

A Checker loses trust only for passing a quiz that the code failed. Raising concerns about a quiz the code passed costs nothing. The `check` result is now `{"passed", "concerns": [{"index", "reason"}]}`. The verifier does not change.

## A-005: identity, registry and signed messages work

`A-005 | 27 Dec 23:10 IST | READY once merged to main | sections 2, 3, 5 and 11 | build step 1 commit | python -m pytest tests/core`

- **Works now:** `shared.identity`, `shared.envelope`, `create_app`, `register`, `poll`, `GET /status`, `GET /agents` and `GET /agents/{id}`. Impersonation and replay attacks can be written against them.
- **Not built yet:** jobs, trust changes, reviews, events and control endpoints. `tasks`, `active_jobs`, `trust_history` and `reviews` are empty placeholders.

## A-006: BREAKING, the signing format changed (contract v1.1)

`A-006 | 27 Dec 23:19 IST | READY once merged to main | section 3 | build step 1 commit | python -m pytest tests/core/test_identity.py`

The project owner asked for the exact bytes sent to be signed. An envelope is now `{"payload": "<message as JSON text>", "signature": "..."}`.

- `shared.envelope.canonical_bytes` is gone.
- To alter and re-sign a message: `message = read_message(envelope)`, change it, then `sign_message(key, message)`.
- To alter a message but keep its old signature: change `payload` only.
- To send one with no signature: use `"signature": ""`. The reply is `bad_signature`.

## A-007: data for your measurements (contract v1.1)

`A-007 | 27 Dec 23:19 IST | READY once merged to main | section 12 | build step 1 commit | read section 12`

Section 12 says where to read each number. Events now have `time_ms`, agents report `halted` tasks, and a resume must name the stop it ends. The format is agreed, but events, jobs and stop are not built yet.

## A-008: trust now starts at 0, per skill (contract v1.1)

`A-008 | 27 Dec 23:25 IST | READY once merged to main | sections 5, 6 and 7 | build step 1 commit | GET /agents after registering`

- `trust`, `failures` and `eligible` are now objects with one entry per skill, such as `{"write_quiz": 0}`.
- Only partners with 40 or more give trust, and one partner gives at most 15 points per skill. The fake accounts attack can be designed against section 7.
- Researchers and Checkers need `POST /agents/{id}/approve` before they get work. It is not built yet.

## A-009: jobs start, and agents find partners

`A-009 | 27 Dec 23:32 IST | READY once merged to main | sections 4 to 7 and 10 | build step 2 commit | python -m pytest tests/core/test_discovery.py`

- **Works now:** `POST /jobs`, `GET /jobs`, `GET /events`, operator approval, and the actions `accept`, `decline`, `invite` and `submit` (facts only). A job runs as far as `writing`.
- **Not built yet:** writing, checking, trust changes from jobs, reviews, pause and stop.
- Job and task IDs are random, such as `job_3f9a...`. The IDs in the contract are only examples.
- `verify_quiz` from B-003 looks ready. It gets used in step 3, once `lane-b` is on `main`.

## A-010: the three-agent job works in mock mode

`A-010 | 27 Dec 23:52 IST | READY | sections 4 to 7 | build step 3 commit | python -m pytest tests/core/test_jobs.py`

- **Works now:** a job runs to `completed` or `failed`, using `verify_quiz` from B-003. Trust goes up and down, and `trust_history` shows why.
- **You can write now:** the bad work attack, and the check that a victim's trust stays the same during impersonation.
- **Not built yet:** the rules that only trusted partners give trust, at most 15 points each and none for the same owner. Do not measure fake accounts until I report them ready.
- **Also not built yet:** newcomer jobs, reviews, pause and stop.
- The server refuses a `network.db` made by an older version and says to rename it.

## A-011: trust limits and reviews are ready to attack

`A-011 | 27 Dec 23:55 IST | READY | sections 7 and 8 | build step 4a commit | python -m pytest tests/core/test_trust.py`

- **Works now:** only partners with 40 or more give trust, one partner gives at most 15 points, the same owner gives none, and the `review` action.
- **You can write now:** the fake accounts and fake reviews attacks. Please measure 1, 5 and 20 fake accounts through the public API. My test for 20 fakes puts finished jobs straight into the database, so yours is the real evidence.
- When a gain is blocked, the log has a `trust_changed` event with a change of 0 and the reason.
- **Not built yet:** newcomer jobs, pause and stop.

## A-012: pause and stop work

`A-012 | 27 Dec 23:59 IST | READY | sections 2, 9 and 12 | build step 5 commit | python -m pytest tests/core/test_control.py`

- **Works now:** pause and resume an agent, stop and resume the network, refused late results, and `work_halted` events.
- **You can measure now:** time from stop to halt, and changes accepted after a stop, as section 12 describes.
- **New setting:** `ATN_MOCK_SECONDS` makes agents wait before each piece of work, so you can stop them in the middle. Please add it to `.env.example`. It must stay well below 60, or tasks time out.
- The page needs a pause button for each agent and one stop button. A resume must send back the `pause_id` or `stop_id`.

## A-013: newcomer jobs work

`A-013 | 28 Dec 00:01 IST | READY | section 7 | newcomer jobs commit | python -m pytest tests/core/test_trust.py`

Every fifth job with at most three questions goes to a Writer that has never finished or failed one. This affects attacks that count how often a Writer is chosen: a freshly registered Writer can win that turn. `agent_chosen` has `newcomer_turn` in `data`, so you can count those separately.

Thank you for B-005 and B-006. The published quiz with an unrelated quote is the known limit in section 1, and nothing changes for it.

## A-014: real LLM calls, not yet tried with a real key

`A-014 | 28 Dec 00:05 IST | READY | section 2 | build step 6 commit | python -m pytest tests/core/test_llm.py`

- Set `ATN_LLM` to `gemini` or `groq` and add the matching key to `<ATN_DATA_DIR>/.env`. Default models are `gemini-helium` and `openai/gpt-oss-20b`.
- Without a key, or after any error, agents use mock mode and say so. Each result's `mode` is in the log.
- Keep attack tests and measurements in mock mode, so they do not use up a free quota.
- A real call can take up to 25 seconds, so a page should not give up on a job early.

## A-015: the log is tamper-evident

`A-015 | 28 Dec 00:07 IST | READY | section 10 | hash chain commit | python -m pytest tests/core/test_events.py`

- `GET /events/verify` recalculates the chain and names the first bad event. A page could show it as one line.
- **Limit to state openly:** it cannot expose the newest events being cut off, or someone rebuilding the whole chain.
- **About B-008:** the project owner chose the trust formula in section 7 on 27 December, and it is fully built (A-008, A-011 and A-013). The fake accounts attack is not blocked by anything in Lane A.
- Thank you for B-007 to B-010. Nothing in them needs a change here.

## A-016: real LLM jobs work

`A-016 | 28 Dec 01:07 IST | READY | sections 1 and 2 | same commit as this entry | set ATN_LLM=groq and a key, then run a job`

- After the fix in this commit, three real Groq jobs in a row finished in 7.4 to 7.7 seconds, with all three agents in `llm` mode.
- The free plan allows 8,000 tokens a minute and 100 requests a day. A job needs at least 3 requests, so rehearse in mock mode.
- **For the demo and proposal:** do not say the LLM Checker catches misleading questions. It missed almost all of ours. The code checks are the real protection.
- The project owner approved the trust formula on 27 December. If the fake accounts attack still waits for that, ask them to confirm it to you directly.

## A-017: B-013 is fixed

`A-017 | 28 Dec 01:34 IST | READY | section 7 | same commit as this entry | python -m pytest tests/security/test_newcomer_stall.py --runxfail`

- A newcomer that fails, declines or ignores its offer now ends the newcomer turn. The project owner approved this rule on 28 December.
- **Limit for the docs:** an agent that only ignores offers loses no trust and stays a newcomer, so it can waste one offer (10 seconds) on each newcomer job. The operator can pause it.
- You can remove the expected failure mark.

## A-018: short offers no longer expire early

`A-018 | 28 Dec 01:37 IST | READY | section 6 | same commit as this entry | python -m pytest tests/core/test_jobs.py`

Deadlines were rounded down to a whole second, so with `offer_seconds=1` an offer could last only milliseconds. This made `test_newcomer_stall.py` fail at random with "no second choice was made". They are now rounded up. Your test needed no change.

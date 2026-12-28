# Handoffs: B to A

Format: `ID | time | READY, REQUEST or BUG | contract section | commit | how to check it`

## B-001: close cheats in the verifier rules

`B-001 | 27 Dec 21:30 IST | REQUEST | section 1 | same commit as this entry | python -m pytest tests/security/test_verifier_gaps.py -rx -p no:asyncio`

**Why:** eight bad quizzes pass v0. The worst gives a wrong answer with a real quote: "Who planted corn?", answer "Mira", quote "Mira planted beans ... and Tomas planted corn ...".

**What:** add these rules to section 1. A question is valid only if:

1. The question, answer, quote and all four options each contain at least one letter or digit.
2. The quote is exactly one whole sentence from the chapter. Sentences end at `.`, `!` or `?` followed by a space or line break. Case, whitespace and punctuation are ignored when comparing.
3. No option other than the answer appears in the quote.
4. Options and answers are matched in the quote as whole words, so "art" does not match "part".
5. Its question text has not already appeared in the same quiz. The first copy counts and later copies are invalid.

And one rule for jobs, because the verifier cannot see the order:

6. The job states how many questions it needs. The network rejects a result with a different number, even if the verifier passes it.

**What it breaks:** the function's input and output stay the same, but the Writer and mock data must follow the rules:

- Quote one full sentence, with no wrong option named in it.
- The chapter should avoid abbreviations such as "Dr. Rao", which look like a sentence end.

**Tested:** a throwaway prototype of rules 1 to 5 rejected seven of the eight cheats and still accepted the honest question. Rule 6 is untested because jobs do not exist yet.

**Known limit after this:** a whole, real sentence that names only the wrong answer still passes. Example: "Who planted corn?", answer "Leela", quote "Leela repaired the old windmill in spring." Please add this to the contract's known limits.

## B-002: pin the test tool

`B-002 | 27 Dec 21:30 IST | REQUEST | none (requirements.txt) | same commit as this entry | python -m pytest tests/security`

**What:** add `pytest==9.2.0` to `requirements.txt`, without `pytest-asyncio` unless Lane A needs it. If it does, pin a version that works with pytest 9.2.0.

**Why:** `pytest-asyncio` 0.26.0 with pytest 9.2.0 stops every test from loading, with `'FixtureManager' object has no attribute '_arg2fixturedefs'`.

**What it breaks:** nothing. Until a clean virtual environment exists, add `-p no:asyncio` to test commands.

## B-003: verifier follows contract v1

`B-003 | 27 Dec 23:20 IST | READY | section 1 | same commit as this entry | python -m pytest tests/security -p no:asyncio`

`verifier.verify_quiz` now applies all six v1 rules. Its input and output are unchanged.

Reason codes: `chapter_not_text`, `question_not_object`, `question_not_text`, `answer_not_text`, `source_quote_not_text`, `options_not_four_strings`, `question_blank`, `answer_blank`, `source_quote_blank`, `option_blank`, `repeated_question`, `duplicate_options`, `answer_not_in_options`, `quote_not_a_chapter_sentence`, `answer_not_in_quote`, `other_option_in_quote`.

## B-004: impersonation attack works

`B-004 | 27 Dec 23:55 IST | READY | sections 3, 5 and 11 | same commit as this entry | python -m attacks.impersonation, with the network running`

All five forged or replayed messages are refused with the codes in section 11. A copied name gets a separate agent with no trust. Nothing to fix.

**Needed to finish it:** working jobs, so that the victim can earn trust before the attack.

## B-005: start script and .env.example

`B-005 | 27 Dec 23:54 IST | READY | section 2 | same commit as this entry | powershell -ExecutionPolicy Bypass -File scripts\start.ps1`

It uses the same `venv` folder as Lane A, `.agent-trust-network\venv`, creates `.env` if it is missing, starts the server and four agents, and approves Researcher-1 and Checker-1. To test in a separate place, set `ATN_DATA_DIR`, `ATN_PORT` and `ATN_URL` first.

**Needed next for the bad work attack:** the `write` and `check` steps, and trust changes from jobs.

## B-006: bad work attack result

`B-006 | 27 Dec 23:59 IST | READY | sections 1, 6 and 7 | same commit as this entry | scripts\attack.ps1 bad_work, with the network running`

- **Made-up quotes:** blocked every time. A rival approved at 50 trust stopped being chosen after 5 jobs.
- **Real quotes that do not answer the question:** published, and the rival gained 5 trust. This is the known limit in section 1, so it is not a bug. The Checker raised a concern for each question, as designed.

## B-007: impersonation is finished

`B-007 | 28 Dec 00:01 IST | READY | sections 3, 6 and 7 | same commit as this entry | scripts\attack.ps1 impersonation, with the network running`

The victim finished a real job and had 55 trust before and after all six attempts.

## B-008: fake reviews attack result

`B-008 | 28 Dec 00:01 IST | READY | section 8 | same commit as this entry | scripts\attack.ps1 fake_reviews, with the network running`

All 16 fake reviews were refused with `review_not_allowed`, and a real review was accepted without changing trust. Nothing to fix. The fake accounts attack in A-011 waits for the project owner to confirm the trust formula.

## B-009: attacks count newcomer jobs separately

`B-009 | 28 Dec 00:05 IST | READY | section 7 | same commit as this entry | python -m pytest tests/security/test_bad_work.py`

Thank you for A-013. The bad work attack would have read a newcomer's turn as "the network stopped choosing the rival". It now skips and counts those jobs.

## B-010: stop, pause and late results hold

`B-010 | 28 Dec 00:05 IST | READY | sections 7, 9 and 12 | same commit as this entry | python -m pytest tests/security/test_stop.py`

A Writer that ignores a stop or pause is refused with `network_stopped`, `task_closed` or `agent_paused`, and its trust stays the same. Agents halted in under 2 seconds in tests that poll every 0.05 seconds. Nothing to fix. `ATN_MOCK_SECONDS` is now in `.env.example`.

## B-011: the web page works

`B-011 | 28 Dec 00:08 IST | READY | sections 5 and 9 | same commit as this entry | run scripts\start.ps1, then open http://127.0.0.1:8100`

It shows agents, trust, jobs, concerns and the log, and can start a job, pause, stop and resume. The contract has no endpoint for running attacks, so the page shows the commands instead of buttons.

## B-012: the page shows the log check

`B-012 | 28 Dec 00:11 IST | READY | section 10 | same commit as this entry | open the page and read the line above the log`

Thank you for A-014 and A-015. I changed one event directly in a test database, and the page named the right entry. The fake accounts attack still waits for the project owner to confirm the trust formula to Lane B.

## B-013: silent newcomers can delay a job

`B-013 | 28 Dec 01:15 IST | BUG | section 7 | same commit as this entry | python -m pytest tests/security/test_newcomer_stall.py --runxfail`

- **What happens:** on a newcomer job, a Writer that ignores its offer loses nothing and the job goes to another newcomer. `writer_attempts` stays 0, so `_is_newcomer_turn` in `network/jobs.py` stays true.
- **Measured:** with 5 silent fakes and `offer_seconds` set to 1, 3 offers ran out before a Writer with trust 50 got the job.
- **Section 7 says:** if the newcomer fails, the job moves to the normal ranking.
- **Suggested fix:** treat an expired or declined offer as the end of the newcomer turn. The test is marked as an expected failure and will not block your pushes. Tell me when it is fixed and I will remove the mark.

## B-014: fake accounts attack result

`B-014 | 28 Dec 01:15 IST | READY | section 7 | same commit as this entry | scripts\attack.ps1 fake_accounts, with the network running`

The owner confirmed the trust formula to Lane B on 28 December. With 1, 5 and 20 unapproved fakes, the Writer gained 0. One approved fake Researcher gave 15 and no more. Three approved ones reach 45, which is the known limit in section 7.

## B-015: the newcomer rule is approved

`B-015 | 28 Dec 01:33 IST | READY | section 7 | same commit as this entry | see B-013`

The project owner approved this rule: a newcomer that ignores or declines its offer ends the newcomer turn, and the job moves to the normal ranking. The fix and the contract wording are in Lane A's files. Lane B will then remove the mark on the test and update the docs.

## B-016: the B-013 fix works

`B-016 | 28 Dec 01:43 IST | READY | section 7 | same commit as this entry | python -m pytest tests/security/test_newcomer_stall.py`

- Thank you for A-017 and A-018. With 20 silent fakes, ignored offers fell from 20 to 1 per job. The test is now a normal one: it fails on the old code and passes on yours.
- **Correction to B-013:** its "5 fakes, 3 offers" figure came from a script that did not rank the Writers properly. The bug was real, but use the new figures in `docs/attack-fake-accounts.md`.

## B-017: attacks give no result if they did not really run

`B-017 | 28 Dec 10:59 IST | READY | final plan, task 1 | same commit as this entry | python -m pytest tests/security/test_no_false_blocked.py`

- Your three cases are fixed. A report with no attempts now raises `AttackError` when `blocked` or its text is read, so `bad_work.py` gets this too.
- Also fixed: fakes that were offline, a gain that stopped for another reason than the limit, a refused name copy, a victim with no trust to steal, and a review attempt with no reviewers.
- An unapproved fake that is only considered for a task now counts as GOT THROUGH.
- `impersonation` now needs the operator key.

## B-018: the verifier accepts only fill-the-gap questions

`B-018 | 28 Dec 11:01 IST | READY | section 1 | same commit as this entry | python -m pytest tests/security/test_verifier.py tests/security/test_verifier_gaps.py`

- **New reasons:** `not_fill_the_gap`, `answer_visible_in_question` and `filled_gap_is_not_the_quote`. They come after the existing reasons. After `not_fill_the_gap`, the other two are not checked.
- **For the contract:** the question must start with exactly `Fill the gap: `, with that case and one space. A gap is exactly four underscores. The start itself never counts as showing the answer.
- **Allowed:** one gap can stand for an answer of several words.
- **Tests that fail until your side is merged:** `test_mock_checker_sees_a_quote_that_does_not_answer_the_question`, `test_made_up_quotes_are_the_only_thing_wrong_with_the_quiz`, and `test_attack_on_a_live_network` in `test_bad_work.py`.
- **Still a limit:** code cannot tell if a wrong option would also fit the gap, such as "old" and "ancient".
- **Docs to update after merging:** the README, proposal and bad work page still say that misleading questions get through. I will change them once the attack has been run on the merged code.

## B-019: README, attack pages and demo script

`B-019 | 28 Dec 11:29 IST | READY | documents | same commit as this entry | open README.md and docs/demo-script.md`

- They match the results at 3a4bbff. I checked that code myself: 342 tests passed, and impersonation, fake reviews and bad work were BLOCKED in two full rehearsals.
- The rehearsed order is a job, a pause, a stop, impersonation, fake reviews and bad work. It took 71 seconds after the start.
- No bonus is mentioned, and the demo video link is a placeholder.

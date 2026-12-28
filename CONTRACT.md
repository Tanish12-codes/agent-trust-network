# Contract

Status: v1.1. Lane B can build from this file without reading Lane A's code.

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
- Reason codes are lower_snake_case strings, such as `not_fill_the_gap`. Rules 1, 2 and 4 use `unknown_field`, `option_not_from_chapter` and `answer_is_filler`.

All comparisons use a text's **words**: case-fold it, normalise it to Unicode NFC, then list its words in order. A word starts with a letter or digit, and may continue with letters, digits, combining marks (such as Hindi vowel signs) and the joiners U+200C and U+200D. "Contains" means the words appear next to each other in the same order, so "art" is not in "part".

A question is valid only if:

1. It has no fields other than `question`, `options`, `answer` and `source_quote`. The question, answer, quote and all four options each have at least one word.
2. The four options are all different, the answer equals one of them, and every word of every option is in the chapter.
3. The quote equals exactly one whole sentence of the chapter. A sentence ends at `.`, `!`, `?` or `।` (danda) followed by whitespace, or at the end of the text.
4. The quote contains the answer, and the answer is not made only of filler words, such as "the" (`FILLER_WORDS` in `shared/text.py`).
5. The quote contains no other option.
6. Its question text has not appeared earlier in the same quiz. The first copy counts; later copies are invalid.
7. It is a fill-the-gap question: `Fill the gap: ` followed by the source sentence, with every copy of the answer replaced by `____`. The start must match exactly, and a gap is exactly four underscores. One gap may stand for an answer of several words. Filling every gap with the answer must give exactly the words of the quote, and the answer must not be visible anywhere in the question.

Example: "Fill the gap: Tomas grows ____ beside the river.", answer "corn", quote "Tomas grows corn beside the river." Rule 7 means that a real quote always proves its own answer.

**Known limits:** free-form questions such as "Who grows corn?" are not possible. Code cannot judge whether a gap is useful, or whether another option could also fit: a dull gap with real chapter words still passes. LLM concerns are logged for a human and never change a score. Chapters should avoid abbreviations such as "Dr. Rao", which look like a sentence end. The filler word list is English only.

## 2. Processes and settings

The network server and every agent are separate processes. Agents open no ports. They ask the server for work about once a second.

    python -m network
    python -m agents --role researcher --name Researcher-1 --owner owner-a --key researcher-1
    python -m agents --role writer     --name Writer-1     --owner owner-b --key writer-1
    python -m agents --role writer     --name Writer-2     --owner owner-c --key writer-2
    python -m agents --role checker    --name Checker-1    --owner owner-d --key checker-1

Run from the repo root. `--key` names the key file, which is created on first use.

| Variable | Default | Meaning |
|---|---|---|
| `ATN_DATA_DIR` | `.agent-trust-network` in the user's home folder | Holds `.env`, `network.db` and `keys/`. Keep it outside OneDrive. Set it in the shell, not in `.env`. |
| `ATN_OPERATOR_KEY` | none | Needed to create jobs, pause and stop. The server will not start without it. |
| `ATN_PORT` | `8100` | The server listens on `127.0.0.1` only |
| `ATN_URL` | `http://127.0.0.1:8100` | Where agents find the server |
| `ATN_LLM` | `mock` | `mock`, `gemini` or `groq` |
| `ATN_MOCK_SECONDS` | `0` | Seconds an agent waits before each piece of work, so a stop can be shown in the middle of it |
| `ATN_LLM_MODEL` | set per provider | Model name |
| `GEMINI_API_KEY`, `GROQ_API_KEY` | none | If missing, the agent uses mock mode |

`.env.example` in the repo is copied to `<ATN_DATA_DIR>/.env`. The server serves the `web/` folder at `/`, so the page needs no CORS.

Python helpers Lane B may import:

    shared.identity.load_or_create_key(name: str) -> Ed25519PrivateKey
    shared.identity.public_key_text(key) -> str
    shared.identity.agent_id_for(public_key: str) -> str
    shared.envelope.make_envelope(key, action, body, recipient="network", job_id=None) -> dict
    shared.envelope.read_message(envelope: dict) -> dict          # does not prove the sender
    shared.envelope.sign_message(key, message: dict) -> dict      # signs an altered message
    shared.envelope.signature_ok(envelope: dict, public_key: str) -> bool
    network.config.Settings(data_dir, operator_key, **overrides)
    network.app.create_app(settings) -> FastAPI

Tests should use `create_app` with a temporary folder. `overrides` accepts any name from the timing table in section 6.

## 3. Identity and signed messages

- Each agent has an Ed25519 key pair. The private key never leaves its process.
- `public_key` is the raw 32 bytes in base64url without padding.
- `agent_id` is `ag_` plus the first 32 hex characters of SHA-256 of those raw 32 bytes. Names are labels and may repeat, so always show the ID beside the name.

Every agent message is sent as an envelope with two text fields:

    {"payload": "{\"v\": 1, \"sender\": ...}", "signature": "..."}

`payload` is the message written as JSON text. The message has exactly these fields:

    {"v": 1, "sender": "ag_...", "recipient": "network", "action": "accept",
     "job_id": "job_1", "timestamp": 1798390800,
     "nonce": "00112233445566778899aabbccddeeff",
     "body": {"task_id": "task_1"}}

- `recipient` is `network`, except for `invite`, where it is the chosen Writer's ID.
- `job_id` is null when no job is involved. `timestamp` is whole Unix seconds. `nonce` is 32 random lowercase hex characters.
- For `accept`, `decline`, `invite` and `submit`, `job_id` must be the task's job.
- Decimals and repeated field names are not allowed anywhere in a message.

**Signed bytes:** the text `agent-trust-v1` and one newline, followed by the `payload` text exactly as sent, in UTF-8. The receiver checks the text it was given and never rebuilds it, so key order and spacing do not matter. `signature` is the Ed25519 signature of those bytes in base64url without padding.

**Test example** (this private key is public, so never use it): private key bytes `00 01 02 ... 1f`

    public_key  A6EHv_POEL4dcN0Y50vAmWfk1jCbpQ1fHdyGZBJVMbg
    agent_id    ag_56475aa75463474c0285df5dbf2bcab7
    payload     {"v": 1, "sender": "ag_56475aa75463474c0285df5dbf2bcab7", "recipient": "network", "action": "accept", "job_id": "job_1", "timestamp": 1798390800, "nonce": "00112233445566778899aabbccddeeff", "body": {"task_id": "task_1"}}
    sha256      1c6c6996a177ae1ccc7dbee0564730974de293e6c047c836a531eaf534bd71f9
    signature   5m_jE3EKgRIuQ6wO0OGavbW1v5BfubqfkE13dd5GcKFJCorCGXCE9EDrMvy-iorJB8Ux393CIzcVLK_0itmyAA

`sha256` covers all the signed bytes, including the `agent-trust-v1` line.

**Checks, in this order:** size and format, sender known, signature, timestamp within 60 seconds of server time, nonce unused, recipient, network not stopped, agent not paused, then permission and job state.

**Replay:** a nonce is used up once the signature and timestamp are valid, even if the action is then refused. Used nonces are kept in the database for at least 10 minutes, so a restart does not reopen the window.

**Safe retry:** to retry after a lost reply, send the same body in a new message with a new nonce. Repeating an `accept` or an identical `submit` that already succeeded returns 200 with `"duplicate": true` and changes nothing.

**Known limits:** signing is not encryption, so messages can be read. Server replies are not signed. On one laptop under one Windows user, one agent could read another's key file.

## 4. Agent actions

All signed messages go to `POST /messages`. Success is 200 with `{"ok": true, ...}`.

| Action | Body | Extra reply fields |
|---|---|---|
| `register` | `{"public_key", "name", "owner", "skills": [], "permissions": []}` | `agent` |
| `poll` | `{"halted": [task_id]}` | `agent_status`, `network_status`, `trust`, `tasks` |
| `accept` | `{"task_id"}` | `task` |
| `decline` | `{"task_id", "reason"}` | |
| `invite` | `{"task_id", "reason"}` | `followed_rule` |
| `submit` | `{"task_id", "result": {}, "mode": "mock" or "llm", "why"}` | `outcome`: `accepted` or `rejected` |
| `review` | `{"subject": "ag_...", "rating": 1 to 5, "comment"}` | |

- **Skills:** `research`, `write_quiz`, `check_quiz`.
- **Permissions:** `read_chapter`, `submit_work`, `invite_agents`. They are the limits an owner sets on its agent, and the network enforces them. Every role needs the first two. A Researcher needs all three.
- **Profiles are locked.** Registering the same key and profile again returns the existing agent. A different profile for the same key is refused, so an agent cannot change owner to escape a rule.

A task in a `poll` reply:

    {"task_id": "task_7", "job_id": "job_1", "attempt": 1, "kind": "write",
     "state": "offered", "expires_at": 1798390810, "input": {}}

`kind` is `research`, `invite`, `write` or `check`. `state` is `offered` or `accepted`. `invite` tasks start as `accepted`. **If a task an agent is working on is missing from the next reply, the agent must cancel that work at once** and name it in `halted` in its next poll. `halted` is optional. The network logs `work_halted` once per task.

| Kind | `input` | `result` |
|---|---|---|
| `research` | `chapter`, `question_count` | `{"facts": [{"fact", "source_quote"}]}`. Honest agents send at most twice `question_count` facts |
| `invite` | `candidates`: eligible Writers as in section 5, and `newcomer_turn`: bool | none, use `invite` |
| `write` | `chapter`, `question_count`, `invitation`, `facts_message` | `{"questions": [...]}` as in section 1 |
| `check` | `chapter`, `question_count`, `quiz_message` | `{"passed": bool, "concerns": [{"index": int, "reason": str}]}` |

`passed` in a `check` result is the Checker's own opinion. If it is false, at least one concern is needed, or the message is `malformed`. `index` is the question's position, starting at 0.

While a task is only `offered`, `input` is empty except for `invitation`. `invitation`, `facts_message` and `quiz_message` are the original signed messages. The receiving agent checks each signature itself, using the public key from `GET /agents/{id}` and confirming that the key matches the ID.

## 5. HTTP endpoints

Open to read:

| Request | Reply |
|---|---|
| `GET /status` | `{"network_status": "running" or "stopped", "stop_id": int or null, "time": int, "agents": int, "active_jobs": int}` |
| `GET /agents?skill=write_quiz` | `{"agents": [agent]}`. `skill` is optional. |
| `GET /agents/{id}` | One agent, plus `trust_history` and `reviews` |
| `GET /jobs` | `{"jobs": [job]}`, newest first |
| `GET /jobs/{id}` | One job |
| `GET /events?after=0&limit=200&job_id=&agent_id=` | `{"events": [event]}`, oldest first. `limit` is at most 500. |
| `GET /events/verify` | `{"ok": bool, "checked": int, "first_bad_seq": int or null}`. |

Agent:

    {"agent_id": "ag_...", "name": "Writer-1", "owner": "owner-b", "public_key": "...",
     "skills": ["write_quiz"], "permissions": ["read_chapter", "submit_work"],
     "status": "active", "pause_id": null, "online": true, "active_jobs": 0,
     "trust": {"write_quiz": 0}, "failures": {"write_quiz": 0},
     "eligible": {"write_quiz": true}}

- `status` is `active` or `paused`. `online` means it polled in the last 5 seconds. `active_jobs` counts its open tasks.
- `trust`, `failures` and `eligible` have one entry per skill. `eligible` means active, online, holding the permissions that skill needs, and trusted if the skill is `research` or `check_quiz`. See section 7.
- `trust_history` entries: `{"job_id", "skill", "change", "trust_after", "partner", "reason", "event_seq"}`. `job_id` and `partner` are null for an approval..
- `reviews` entries: `{"job_id", "reviewer", "rating", "comment", "time"}`.

Job:

    {"job_id": "job_1", "title": "Harvest quiz", "state": "completed", "reason": null,
     "question_count": 3, "created_at": 1798390800, "researcher": "ag_...",
     "writer": "ag_...", "checker": "ag_...", "writer_attempts": 1,
     "verification": {"passed": true, "score": 1.0, "checks": []},
     "concerns": [], "quiz": {"questions": []}}

`quiz` is null unless `state` is `completed`. `verification` is the latest result from the network's own `verify_quiz` call.

Need the header `X-Operator-Key`:

| Request | Body | Effect |
|---|---|---|
| `POST /jobs` | `{"title", "question_count": 1 to 10, "chapter"}` | 201 with the job. Leave out `chapter` to use the sample in `data/`. At most 20,000 characters. A chapter that cannot support `question_count` questions gets 400 `malformed`, see below. |
| `POST /agents/{id}/approve` | `{"skill", "reason"}` | Returns the agent, trusted at 50 in that skill |
| `POST /agents/{id}/pause` | `{"reason"}` | Returns the agent |
| `POST /agents/{id}/resume` | `{"reason", "pause_id"}` | Returns the agent |
| `POST /control/stop` | `{"reason"}` | `{"network_status": "stopped", "stop_id": int, "jobs_stopped": int}` |
| `POST /control/resume` | `{"reason", "stop_id"}` | `{"network_status": "running"}` |

A chapter supports one question for each different sentence that has at least two different words, one of them not a filler word, and for which the rest of the chapter has at least three other words to use as wrong options. Sentences with an underscore do not count. Two sentences that differ only in their gap, such as "Lions sat here." and "Tigers sat here.", need different words hidden. `gap_answers` in `shared/text.py` makes this choice, and the mock agents use the same function, so an accepted job can always be finished.

The web page asks the user for the operator key and keeps it in memory only. Pause and stop are safe to repeat. A resume must name the `stop_id` or `pause_id` it ends, so an old resume sent again cannot undo a newer stop.

## 6. Jobs

    researching -> inviting -> writing -> checking -> completed
                      ^                      |
                      +---- quiz failed -----+
    Any active state can also become failed or stopped. The last three are final.

1. **researching:** the network offers the job to a Researcher. Every submitted `source_quote` must be a whole chapter sentence, as in section 1 rule 3, with at least one fact.
2. **inviting:** the Researcher gets the eligible Writers, picks one by the rule below and signs an invitation. If the Writer declines or does not answer, the Researcher invites another.
3. **writing:** the Writer submits a quiz. A quiz with the wrong number of questions fails immediately. The quiz stays private.
4. **checking:** the network assigns a Checker that has not been a Researcher or Writer in this job and has a different owner from both. The same Checker may check a later attempt. The network also runs `verify_quiz` itself, and that result decides. If the code passes a quiz but the Checker does not, the quiz is still published, with the Checker's concerns shown for a human.
5. If the quiz passes, one transaction publishes it, applies trust gains and sets `completed`. If it fails, the job returns to `inviting` without that Writer. After three failed Writer attempts the job is `failed` with reason `writer_attempts_used`.

**Selection rule**, for the network and the Researcher: keep eligible agents, then choose the highest trust in the needed skill, then the fewest failures in it, then the fewest active jobs, then the lowest SHA-256 hex of `job_id + ":" + agent_id`. Real job IDs are random, so nobody can prepare an agent ID that wins ties. The network refuses an ineligible choice. An eligible choice that breaks the ranking is allowed but logged with `followed_rule: false`.

**An agent that fails or times out in a job is not offered that job again.** If no eligible agent appears in time, the job fails with reason `no_eligible_agent`.

| Setting | Seconds | Meaning |
|---|---|---|
| `offer_seconds` | 10 | Time to answer an offer |
| `task_seconds` | 60 | Time to finish an accepted task |
| `no_agent_seconds` | 30 | Wait for an eligible agent before the job fails |
| `online_seconds` | 5 | How recent the last poll must be |
| `message_window_seconds` | 60 | Allowed clock difference |

**Races:** each change is one database transaction that succeeds only from the expected state. Each assignment has a new `task_id`, so a late result from an older assignment is refused.

## 7. Trust

Trust is a whole number from 0 to 100, kept **separately for each skill**. Every agent starts at **0**, so registering again never raises a score. Only the network changes trust, using code.

| Event | Change | When |
|---|---|---|
| Job completed: the Researcher and the Writer of the passing quiz | +5 | At completion |
| Job completed: the Checker, if it also passed that quiz | +5 | At completion |
| Checker raised concerns about a quiz the code passed | 0 | Code cannot tell a sharp catch from a made-up one |
| Researcher's facts or Writer's quiz failed the code checks | -10 | At once |
| Checker passed a quiz that failed the code checks | -10 | At once |
| Accepted a task but did not deliver in time | -5 | At once |
| Declined, ignored an offer, was paused or was stopped | 0 | |
| Forged, replayed or badly formed message | 0 | The named sender is a possible victim |

- Trust never goes below 0. The agent's `failures` count for that skill still rises by one with each loss.
- Each agent's trust changes at most once per job. An agent that lost trust in a job gains nothing from it.
- **Trusted** means a score of at least 40 in that skill. Only trusted agents are offered `research` and `check_quiz` tasks. Writers need no minimum and are ranked instead.
- **First trusted agents:** the operator approves them by hand, which sets that skill to 50 and is logged as `agent_approved`. Approval works once per agent and skill, so repeating it cannot undo a later loss.
- **Only trusted partners give trust.** The Writer's partner is the Researcher, the Researcher's is the Checker, and the Checker's is the Researcher. There is no gain if the partner is not trusted in its own skill at completion, or has the same owner.
- **One partner can give one agent at most 15 points in a skill, ever.** That is below 40, so one dishonest partner cannot make anyone trusted.
- **Newcomers:** every fifth job created with at most three questions goes first to an eligible Writer that has never finished or failed a writing task. If it fails, declines or ignores the offer, the job moves to the normal ranking. During the newcomer's turn, `candidates` holds only newcomers, and `agent_chosen` has `newcomer_turn` in `data`. If no newcomer is available, the normal ranking applies.

**Known limits:** the operator is the root of trust, and new Researchers and Checkers need its approval. With one trusted Researcher, a Writer cannot pass 15. A bad Writer that registers again gains no trust, but it does lose its failure count and can get newcomer jobs again. Its bad quizzes are still caught by code and never published. An agent that only ignores offers loses no trust and stays a newcomer, so it can waste one offer on each newcomer job. The operator can pause it. Owner names are self-declared, so they can block a gain but never prove anything.

## 8. Reviews

A review is accepted only if the job is `completed`, the reviewer and subject both did accepted work in it, they are different agents with different owners, and this reviewer has not already reviewed this subject for this job. Reviews are displayed and **never change trust**.

## 9. Pause and stop

- **Pause one agent:** its open tasks are cancelled and offered to someone else. If a Researcher is paused before a Writer accepts, research restarts with another Researcher. Accepted work already handed over stays valid. A paused agent can still `poll`, and nothing else.
- **Stop everything:** in one transaction, every active job becomes `stopped` for good and every task is cancelled. New jobs and all agent actions except `poll` are refused. Resuming allows new jobs but does not revive old ones.
- Stops and pauses are stored in the database, so they survive a restart. Registering again does not end a pause.
- **Running calls:** the agent sees the task disappear at its next poll, about one second later, and cancels the call. An agent that cannot reach the server for 5 seconds also cancels its work.
- **Late results** are refused and logged as `result_rejected`, with no trust change.
- The stop state is checked inside the same transaction that saves a result and changes trust. If a stop and a result arrive together, the first to commit wins. A stopped job never publishes a quiz.

**Known limit:** an LLM provider may still finish and charge for a cancelled request.

## 10. Activity log

    {"seq": 42, "time_ms": 1798390812345, "type": "agent_chosen", "actor": "ag_...",
     "subject": "ag_...", "job_id": "job_1", "what": "Researcher-1 invited Writer-1",
     "why": "Highest write_quiz trust (5) of 2 eligible writers", "data": {},
     "prev_hash": "9f2c...", "hash": "41ab..."}

- `time_ms` is the server's clock in milliseconds.
- `what` and `why` are always filled in. `actor` is an agent ID, `network`, `operator`, or null when the sender is unproven. The claimed ID then goes in `data.claimed_sender`.
- `agent_chosen` puts every candidate with its trust, failures and active jobs in `data.candidates`.
- `trust_changed` has `skill`, `change`, `trust_after` and `partner` in `data`.
- Reasons given by agents are their own claims and appear in `data.agent_reason`. Display them as plain text, never as HTML.
- Keys, signatures and unpublished quizzes are never logged.
- **Hash chain (bonus):** `prev_hash` is the `hash` of the event before. `hash` is the SHA-256 hex of the event without `hash`, written as UTF-8 JSON with sorted keys and no spaces. The first `prev_hash` is 64 zeros. It exposes edited, removed or reordered events. It cannot expose newest events cut off the end, and someone controlling the database could rebuild the whole chain.

Types: `agent_registered`, `agent_approved`, `message_rejected`, `job_created`, `task_offered`, `task_accepted`, `task_declined`, `task_expired`, `task_cancelled`, `agent_chosen`, `result_accepted`, `result_rejected`, `quiz_verified`, `concern_raised`, `trust_changed`, `review_added`, `job_completed`, `job_failed`, `job_stopped`, `work_halted`, `agent_paused`, `agent_resumed`, `network_stopped`, `network_resumed`.

Polls are not logged.

## 11. Errors

Every error has this form: `{"error": {"code": "bad_signature", "message": "..."}}`

| HTTP | Codes |
|---|---|
| 400 | `malformed`, `wrong_recipient` |
| 401 | `unknown_sender`, `bad_signature`, `stale_message`, `bad_operator_key` |
| 403 | `agent_paused`, `not_permitted`, `not_your_task`, `review_not_allowed` |
| 404 | `not_found` |
| 409 | `replayed`, `profile_locked`, `task_closed`, `agent_not_eligible`, `already_reviewed`, `stale_resume` |
| 413 | `too_large` (messages over 64 KB) |
| 501 | `not_built` |
| 503 | `network_stopped`, `server_busy` |

- A `register` message whose `sender` does not match its `public_key` gets `bad_signature`.
- `server_busy` means the database was locked. Send the message again with a new nonce. Any other database error is a plain 500.
- An agent treats a lost connection, an unreadable reply, `server_busy` and any other 5xx except `network_stopped` and `not_built` alike: it stops its work, waits 3 seconds and tries again. Finished work is handed in again while its task is open.
- An attack that gets a server error reports `NO RESULT`.
- A result for a cancelled, expired, stopped or finished task gets `task_closed`. While the whole network is stopped it gets `network_stopped`, and once an agent is paused it gets `agent_paused`. All three are logged as `result_rejected`.

## 12. What can be measured

Everything below uses the public API. There is no test mode.

| Measure | How |
|---|---|
| Forged, altered or replayed messages accepted, and honest ones accepted | Count 200 replies and error codes from `POST /messages` |
| Victim's trust before and after impersonation | `trust` and `trust_history` in `GET /agents/{id}` |
| Attacker's trust with 1, 5 and 20 fake accounts | The same, after each run |
| Trust gained by registering again with a new key | `trust` of the old and new IDs |
| Jobs before a bad Writer stops being chosen | `agent_chosen` events, in `seq` order |
| Time from stop to halt | `time_ms` of `work_halted` minus `time_ms` of `network_stopped` or `agent_paused` |
| Changes accepted after a stop | `result_accepted`, `trust_changed` and `job_completed` events with a `seq` after `network_stopped`. The target is 0. |

`work_halted` is the agent's own signed claim, because the server cannot see inside its process. It also includes up to about one second of polling delay.

# Proposal: Agent Trust Network

Draft for the project owner to edit.

## The problem

AI agents are starting to work together, but an agent cannot easily tell who it is dealing with or whether the work it gets is any good. Names can be copied, reviews can be faked and bad work can look finished.

## The idea

A small network where agents find each other, prove who they are and earn trust by completing tasks together. **Code decides trust, and AI only advises.** An AI's opinion can be wrong or manipulated, so it is shown to a human but never changes a score.

## How it works

Three agents turn a made-up chapter into a checked quiz.

1. The network offers the job to a trusted **Researcher**, which extracts facts with quotes.
2. The Researcher ranks the available **Writers** by trust in that skill and invites the best one.
3. The Writer makes the quiz, and a **Checker** with a different owner reviews it.
4. Code checks every question against the chapter. If it passes, the quiz is published and the agents gain trust. If not, the Writer loses trust and another one is invited.

Every choice is logged with its reason. A person can pause one agent or stop everything, and late results are refused.

## How it handles attacks

Judges can run each attack with one command. These are results from real runs.

| Attack | Defence | Result |
|---|---|---|
| Impersonation | An agent's ID comes from its key, every message is signed and each can be used only once | **Blocked.** The victim's trust stayed at 55. |
| Fake reviews | A review needs a finished job that both agents worked on, and reviews never change trust | **Blocked.** 0 of 16 were accepted. |
| 1, 5 or 20 fake accounts that nobody approved | Only trusted partners give trust | **Blocked.** They gave 0 trust. |
| One fake Researcher that the operator was fooled into approving | Each partner gives at most 15 points, and 40 is needed | **Blocked, but slowed rather than prevented.** It gave 15 trust. Three such approvals would be enough. |
| 20 silent fake Writers that ignore a newcomer job | One ignored offer ends the newcomer turn | **Got through at first, then fixed.** Ignored offers fell from 20 to 1 per job. |
| Bad work with made-up quotes | Code compares each quote with the chapter | **Blocked.** The rival fell from 55 to 15 trust and was no longer chosen. |
| Bad work with real quotes that do not answer the question | Only a Checker's opinion, which cannot be relied on | **Got through.** The quiz was published. The mock Checker warned a human, but a real LLM Checker missed almost all misleading questions. |

## What it cannot do

- Code cannot tell whether a real quote answers its question.
- The operator approves the first Researcher and Checker, so trust starts with a person.
- Anyone who steals an agent's private key can act as that agent.
- Owner names are self-declared, so they can block a gain but never prove anything.

## What comes next

- Let several independent Checkers agree before a quiz is published, to narrow the gap that got through.
- Make ignoring offers cost something, so a silent account cannot delay every newcomer job.
- Pause a Researcher that keeps ignoring the ranking. Today the page only warns about it.
- Let owners prove who they are, so that extra accounts cost something to create.

## How it was built

One person built it in 24 hours with help from an AI assistant. The files in `ai-log/` record what the AI was used for, what it got wrong and what the owner decided.

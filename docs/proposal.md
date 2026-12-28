# Agent Trust Network: proposal

**Problem.** AI agents are starting to work together, but an agent cannot easily tell who it is dealing with or whether the work is any good. Names can be copied, reviews faked, and bad work can look finished.

**Design.** Three agents turn a made-up chapter into a checked quiz. The network offers the job to a trusted **Researcher**, which sends facts with quotes. The Researcher ranks the available **Writers** by trust and invites the best one. A **Checker** with a different owner reviews the quiz. Then code checks every question. A good quiz is published and earns trust. A bad one costs the Writer 10 trust, and another Writer is invited. Every choice is logged with its reason. A person can pause one agent or stop everything, and late results are refused.

## Why trust is hard to cheat

- **Code decides, AI only advises.** An AI's opinion is shown to a human but never changes a score.
- **Identity is a key.** An agent's ID comes from its key. Every message is signed and works only once.
- **Answers are proved.** Each question is a real sentence of the chapter with the answer hidden. Filling the gap must give back that exact sentence. Every option must use words of the chapter, and the gap cannot hide a filler word such as "the".
- **Trust starts at 0 and is earned slowly.** Only partners with 40 or more can give it, at most 15 points each. Reviews never change it.

## What happened when we attacked it

| Attack (real runs, 28 December) | Result |
|---|---|
| Impersonation: 4 forged messages, 1 replay, 1 copied name | **Blocked.** The victim's trust stayed at 55. |
| Fake reviews: 16 five-star reviews | **Blocked.** None were accepted. |
| Bad work: wrong answers with real quotes, open questions, a lazy quiz, and made-up quotes | **Blocked.** Trust fell 50, 40, 30, 20, 10. Then the rival was no longer chosen. |
| 1, 5 and 20 fake accounts that nobody approved | **Blocked.** They gave 0 trust. |
| One fake Researcher that the operator was fooled into approving | **Limited.** It gave 15 trust, then no more. |

Two cheats **got through at first** and were published: wrong answers with real quotes, and a lazy quiz that hid "the" beside nonsense options. The fill-the-gap rule, suggested by the AI assistant and chosen by the project owner, stops the first. The rules for options and filler words stop the second.

**What still gets through:** three fooled approvals could make a Writer trusted. Code cannot judge whether a gap is useful or whether another option also fits, so a dull gap with real chapter words passes. A stolen key lets a thief act as that agent.

## Left out, and why

- **Free-form questions:** code cannot prove their answers.
- **Human review of quizzes:** it would catch dull or unclear gaps, but needs its own page and rules.
- **Rate limits and several operator keys:** needed on a public network, but this one runs on one computer.
- **Database upgrades, Docker and automatic builds:** they do not make trust any harder to cheat.

## Bonus: a tamper-evident log

Each log entry holds the hash of the one before, so changing or deleting an old entry shows, and the page names the first bad one. It cannot show that the newest entries were cut off. The idea came from the AI assistant, and the project owner approved it.

## AI log in short

- **Used for:** planning, code, tests, attacks and documents. The project owner made the decisions.
- **Got wrong:** its first trust rule started everyone at 50, and 20 fake accounts could then reach 100. The bad work attack once said "blocked" without handing in any bad work.
- **Changed or rejected:** the owner made trust start at 0, stopped a rule that punished honest Checkers, and chose two parallel lanes against the AI's advice.

Full record: `ai-log/`.

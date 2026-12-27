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

`A-003 | 27 Dec 22:50 IST | accepted, not done yet | none | none | none`

`requirements.txt` will pin `pytest==9.2.0` without `pytest-asyncio`. It arrives with build step 1.

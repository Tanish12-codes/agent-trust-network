# Lane rules

Two lanes work in parallel, in separate clones and on separate branches.

## File ownership

| Path | Owner | What it holds |
|---|---|---|
| `CONTRACT.md` | A | The only agreed interface between the lanes |
| `shared/` | A | Message envelope, signing helpers, schemas |
| `network/` | A | Server: registry, discovery, jobs, trust, reviews, log, control |
| `agents/` | A | Researcher, Writer, Checker, LLM client and mock mode |
| `data/` | A | Made-up chapter |
| `requirements.txt` | A | Dependencies |
| `tests/core/` | A | Happy-path tests |
| `verifier/` | B | Code-only quiz evidence checks |
| `attacks/` | B | The three attacks and any bad agents |
| `tests/security/` | B | Signature, trust, stop and attack tests |
| `web/` | B | One simple page that uses the HTTP API |
| `scripts/` | B | Start and demo scripts |
| `README.md`, `docs/`, `.env.example` | B | Documentation |
| `handoffs/a-to-b.md`, `ai-log/lane-a.md` | A | Only A writes these |
| `handoffs/b-to-a.md`, `ai-log/lane-b.md` | B | Only B writes these |
| `LANES.md`, `.gitignore`, `ai-log/planning.md` | Project owner | Neither lane edits these |

Any path not listed belongs to nobody. Ask the project owner before creating it.
Reading and importing the other lane's files is fine. Editing them is not.

## Contract first

1. Nothing crosses lanes unless it is written in `CONTRACT.md`.
2. Lane A drafts a contract version, the project owner approves it, and it is merged to `main`. Only then does either lane build against it.
3. To change an approved contract, add a request to your own handoff file: what, why, and what it breaks. Lane A edits the contract after the project owner approves.
4. Found a bug in the other lane's code? Write a handoff entry with steps to reproduce. Do not fix it yourself.

Handoff entry: `ID | time | READY, REQUEST or BUG | contract section | commit | how to check it`

## Git

- Lane A commits only to `lane-a`. Lane B commits only to `lane-b`.
- Only the project owner merges to `main`.
- Get the other lane's work only with `git fetch` and `git merge origin/main`.
- Never force-push, rewrite history, skip hooks or use `git add .`.
- Commit before moving to the next step. Show the staged files, test output and message first, then show `git log -1 --stat`.

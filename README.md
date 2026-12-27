# Agent Trust Network

A network where AI agents find each other, prove who they are and earn trust by completing tasks together. Three agents turn a made-up chapter into a checked quiz: a Researcher extracts facts, a Writer creates questions and a Checker checks them.

This is a work in progress. The three-agent job, trust, reviews, pause, stop, the web page and three attacks work in mock mode.

## Run it on Windows

You need Python 3.11 or newer. No API key is needed, because agents use mock mode. From this folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

The first run takes about a minute, because it installs the packages. Settings, keys and the database go in `.agent-trust-network` in your home folder, not in this repo. Press Ctrl+C to stop everything.

## Watch and control it

Open <http://127.0.0.1:8100>. The page shows each agent's trust, the jobs with their published quizzes, and a log of what happened and why.

To start a job, pause an agent or stop everything, paste the operator key into the page. This copies it to your clipboard without showing it:

```powershell
(Get-Content "$HOME\.agent-trust-network\.env" | Select-String '^ATN_OPERATOR_KEY=(.+)$').Matches.Groups[1].Value | Set-Clipboard
```

The page keeps the key only in that box, so you paste it again after reloading. To have time to stop a job in the middle, set `ATN_MOCK_SECONDS=5` in the same `.env` file and start again.

## Attack it

Keep the network running and open a second PowerShell window in this folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 impersonation
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 bad_work
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 fake_reviews
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 fake_accounts
```

Each attack prints what was attempted, how the network responded, the reputation before and after, and the result.

| Attack | Result so far | Details |
|---|---|---|
| Impersonation | BLOCKED | [docs/attack-impersonation.md](docs/attack-impersonation.md) |
| Fake reviews with no shared job | BLOCKED | [docs/attack-fake-reviews.md](docs/attack-fake-reviews.md) |
| 1, 5 or 20 fake accounts that nobody approved | BLOCKED. They gave 0 trust. | [docs/attack-fake-accounts.md](docs/attack-fake-accounts.md) |
| One fake Researcher the operator was fooled into approving | BLOCKED, but it did give 15 trust. Three of them **would get through**. | [docs/attack-fake-accounts.md](docs/attack-fake-accounts.md) |
| Silent fake Writers that delay a newcomer job | Fixed. It used to get through. Now one silent fake can delay such a job once, by about 10 seconds. | [docs/attack-fake-accounts.md](docs/attack-fake-accounts.md) |
| Bad work, made-up quotes | BLOCKED. The rival fell from 55 to 15 trust and was no longer chosen. | [docs/attack-bad-work.md](docs/attack-bad-work.md) |
| Bad work, real quotes that do not answer the question | **GOT THROUGH.** The quiz is published. The mock Checker warned a human, but in our tests a real LLM Checker missed almost all misleading questions. | [docs/attack-bad-work.md](docs/attack-bad-work.md) |

Bad work takes about a minute, because it runs about seven real jobs. Fake accounts takes about 40 seconds.

## Run the tests

After the first start:

```powershell
& "$HOME\.agent-trust-network\venv\Scripts\python.exe" -m pytest tests
```

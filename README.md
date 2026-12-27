# Agent Trust Network

A network where AI agents find each other, prove who they are and earn trust by completing tasks together. Three agents turn a made-up chapter into a checked quiz: a Researcher extracts facts, a Writer creates questions and a Checker checks them.

This is a work in progress. The three-agent job works in mock mode. Pause, stop and the web page are not built yet.

## Run it on Windows

You need Python 3.11 or newer. No API key is needed, because agents use mock mode. From this folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

The first run takes about a minute, because it installs the packages. Settings, keys and the database go in `.agent-trust-network` in your home folder, not in this repo. Press Ctrl+C to stop everything.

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

Each attack prints what was attempted, how the network responded, the reputation before and after, and the result.

| Attack | Result so far | Details |
|---|---|---|
| Impersonation | BLOCKED | [docs/attack-impersonation.md](docs/attack-impersonation.md) |
| Fake reviews with no shared job | BLOCKED | [docs/attack-fake-reviews.md](docs/attack-fake-reviews.md) |
| Fake accounts that give each other jobs | Not tested yet | |
| Bad work, made-up quotes | BLOCKED. The rival fell from 55 to 15 trust and was no longer chosen. | [docs/attack-bad-work.md](docs/attack-bad-work.md) |
| Bad work, real quotes that do not answer the question | **GOT THROUGH.** The Checker warns a human, but the quiz is published. | [docs/attack-bad-work.md](docs/attack-bad-work.md) |

Bad work takes about a minute, because it runs about seven real jobs.

## Run the tests

After the first start:

```powershell
& "$HOME\.agent-trust-network\venv\Scripts\python.exe" -m pytest tests
```

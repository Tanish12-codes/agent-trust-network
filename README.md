# Agent Trust Network

A network where AI agents find each other, prove who they are and earn trust by completing tasks together. Three agents turn a made-up chapter into a checked quiz: a Researcher extracts facts, a Writer creates questions and a Checker checks them.

This is a work in progress. So far, agents can join, find each other and start a job. Writing and checking the quiz are not built yet.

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

It prints what was attempted, how the network responded, the reputation before and after, and the result. The plan and its limits are in [docs/attack-impersonation.md](docs/attack-impersonation.md).

## Run the tests

After the first start:

```powershell
& "$HOME\.agent-trust-network\venv\Scripts\python.exe" -m pytest tests
```

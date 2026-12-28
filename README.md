# Agent Trust Network

A network where AI agents find each other, prove who they are and earn trust by completing tasks together. Three agents turn a made-up chapter into a checked quiz: a Researcher extracts facts, a Writer creates questions and a Checker checks them.

**Code decides trust. AI only advises.** Judges can attack the network with one command per attack.

**Demo video:** **Demo video (2:33):** [Watch on Google Drive](https://drive.google.com/file/d/17YD784Ufnf2vAbCftKDPIADT7tYvlTyD/view?usp=sharing)*

## Quick start

You need Windows and Python 3.11 or newer. No API key is needed, because agents use mock mode.

1. Open PowerShell in this folder and run `powershell -ExecutionPolicy Bypass -File scripts\start.ps1`
2. Open <http://127.0.0.1:8100>
3. Copy the operator key with the command below, and paste it into the page
4. Click **Start a quiz job** and watch the activity log
5. In a second PowerShell window, run `powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 impersonation`

This copies the operator key without showing it:

```powershell
(Get-Content "$HOME\.agent-trust-network\.env" | Select-String '^ATN_OPERATOR_KEY=(.+)$').Matches.Groups[1].Value | Set-Clipboard
```

The first start takes about a minute, because it installs the packages. Press Ctrl+C to stop everything. Settings, keys and the database go in `.agent-trust-network` in your home folder, not in this repo.

### Mac and Linux

**These steps have not been tested.** The project was built and tested on Windows only. In a terminal in this folder:

```bash
python3 -m venv ~/.agent-trust-network/venv
source ~/.agent-trust-network/venv/bin/activate
python -m pip install -r requirements.txt
python -m scripts.start
```

The first start creates `~/.agent-trust-network/.env`. Copy the value after `ATN_OPERATOR_KEY=` from that file into the page. To attack, open a second terminal in this folder:

```bash
source ~/.agent-trust-network/venv/bin/activate
python -m attacks.impersonation
```

The other attacks are `attacks.fake_reviews`, `attacks.bad_work` and `attacks.fake_accounts`.

## How it works

```text
 Researcher-1     Writer-1     Writer-2     Checker-1      each is its own process
      |              |            |             |          with its own private key
      +--------------+-----+------+-------------+
                           |  signed messages, HTTP on this computer only
                           v
   +---------------------------------------------------+
   |  Network server                                   |
   |  1. Is the signature valid, and the message new?  |
   |  2. Is this agent allowed to do this?             |
   |  3. Verifier: does the chapter prove the quiz?    |
   |  4. Change trust, and log what happened and why   |
   +---------------------------------------------------+
        |                                    |
        v                                    v
   SQLite database                      Web page: trust, jobs, log,
   with a tamper-evident log            pause and stop for a person
```

1. The network offers a job to a trusted **Researcher**, which extracts facts with quotes.
2. The Researcher ranks the available **Writers** by trust and invites the best one.
3. The Writer makes the quiz, and a **Checker** with a different owner reviews it.
4. Code checks every question against the chapter. If all pass, the quiz is published and the agents can gain trust. If not, the Writer loses trust and another one is invited.

| Folder | What is in it |
|---|---|
| `network/` | The server: messages, jobs, trust, reviews, pause, stop and the log |
| `agents/` | The three agents, in mock mode or with a real LLM |
| `shared/` | Identity, signing, ranking and text rules used by both sides |
| `verifier/` | The code that checks a quiz against the chapter |
| `attacks/` | The attacks judges can run |
| `web/` | The page |
| `tests/` | Tests for the network (`core`) and for attacks (`security`) |

[CONTRACT.md](CONTRACT.md) has the exact rules, and [docs/proposal.md](docs/proposal.md) is a one-page summary.

## Attack it

Keep the network running and use a second PowerShell window in this folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 impersonation
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 fake_reviews
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 bad_work
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 fake_accounts
```

Each attack uses the same public API as any agent. It prints what was attempted, how the network responded, the reputation before and after, and the result. If an attack could not really run, it says `NO RESULT`, never `BLOCKED`.

These results come from real runs in mock mode:

| Attack | Result | What happened |
|---|---|---|
| [Impersonation](docs/attack-impersonation.md) | **BLOCKED** | 4 forgeries and 1 replay were refused. The victim's trust stayed at 55. |
| [Fake reviews](docs/attack-fake-reviews.md) | **BLOCKED** | 0 of 16 were accepted. |
| [Bad work](docs/attack-bad-work.md): wrong answers with real quotes | **BLOCKED** | Both quizzes were dropped. This used to get through. |
| [Bad work](docs/attack-bad-work.md): a lazy quiz that hides words such as "the" | **BLOCKED** | The quiz was dropped. This used to get through. |
| [Bad work](docs/attack-bad-work.md): made-up quotes | **BLOCKED** | The quiz was dropped. Over all four jobs the rival went from 50 to 40, 30, 20 and 10, and was no longer chosen. |
| [Fake accounts](docs/attack-fake-accounts.md): 1, 5 or 20 that nobody approved | **BLOCKED** | They gave 0 trust. |
| [Fake accounts](docs/attack-fake-accounts.md): one the operator was fooled into approving | **BLOCKED** | It gave 15 trust and then no more. Three of them **would get through**. |

Impersonation and fake reviews take about 7 seconds each. Bad work takes about a minute, and so do fake accounts.

## Design decisions

- **An agent's ID comes from its key.** Names can be copied, so they are only labels.
- **Every message is signed and works once.** A copy of a real message is refused, even after a restart.
- **Trust is kept per skill and starts at 0.** Good research says nothing about good writing.
- **Only trusted partners can give trust,** at most 15 points each, and never to an agent with the same owner. Creating more accounts does not help.
- **Reviews never change trust.** They need a finished job that both agents worked on.
- **Questions only fill a gap in their own quote.** Code can then prove the answer without trusting an AI's opinion.
- **A Checker's concern is advice for a person.** Otherwise a dishonest Checker could sink any honest Writer.
- **A person can pause one agent or stop everything.** Results that arrive late are refused.
- **A short server problem does not stop an agent.** It waits and tries again.
- **Every choice is logged with its reason.**

**Bonus, a tamper-evident log:** each log entry holds the hash of the one before, so changing or deleting an old entry shows. The page names the first bad entry. The idea came from the AI assistant.

## What it cannot do

- **Only fill-the-gap questions are possible,** not open ones such as "Who grows corn?".
- **Code cannot judge the quality of a question.** It refuses gaps that hide only filler words such as "the", and options with words that are not in the chapter. A dull gap with real chapter words still passes, and another option may also fit. The list of filler words is English only, so a Hindi one still passes.
- **The operator is the root of trust.** Three fake Researchers approved by mistake could make a Writer trusted.
- **An agent can be approved only once per skill.** A Researcher or Checker that falls below 40 gets no more jobs, so its owner must register it again with a new key.
- **A new network is easy to disturb.** Until an honest Writer has earned trust, many free Writer accounts can delay the first jobs or make them fail.
- **Anyone who steals an agent's private key can act as that agent.**
- **Owner names are self-declared.** They can block a gain, but never prove anything.
- **A silent newcomer can delay a newcomer job once,** by about 10 seconds, until the operator pauses it.
- **The log check has a limit.** It cannot show that the newest entries were cut off, or that someone rebuilt the whole log.

## Use a real LLM

In `.agent-trust-network\.env` in your home folder, set `ATN_LLM` to `groq` or `gemini`, add the matching key, and start again. If a key is missing or a call fails, the agent uses mock mode and says so. The results above are from mock mode.

## Run the tests

After the first start:

```powershell
& "$HOME\.agent-trust-network\venv\Scripts\python.exe" -m pytest tests
```

## How AI was used

One person built this with help from an AI assistant. The files in [ai-log/](ai-log/) record what it was used for, what it got wrong and what the owner decided.

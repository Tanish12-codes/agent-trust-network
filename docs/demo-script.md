# Demo script: 3 minutes

The commands in the plan were rehearsed in this order on a new network in mock mode. Without talking they took 84 seconds. The spoken lines are suggestions, so use your own words.

## Before recording

Use a separate data folder, so that the demo starts with clean scores and your normal network is left alone.

1. In PowerShell window 1, in this folder:

```powershell
$env:ATN_DATA_DIR = "$HOME\.agent-trust-network-demo"
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

2. In PowerShell window 2, in this folder, set the same data folder, then copy the operator key:

```powershell
$env:ATN_DATA_DIR = "$HOME\.agent-trust-network-demo"
```

```powershell
(Get-Content "$env:ATN_DATA_DIR\.env" | Select-String '^ATN_OPERATOR_KEY=(.+)$').Matches.Groups[1].Value | Set-Clipboard
```

3. Open <http://127.0.0.1:8100> and paste the key. The page hides it. Never open the `.env` file while recording.
4. Do one full practice run, then press Ctrl+C in window 1. For a new clean start, use another folder name, such as `.agent-trust-network-demo2`, in both windows.

The first start with a new folder takes about a minute, because it installs the packages.

## The plan

| Time | Do | Say | Measured |
|---|---|---|---|
| 0:00 | Show the page | "AI agents can work together, but how does one know whom to trust? Here, code decides trust and AI only advises." | |
| 0:15 | Click **Start a quiz job**. Open the published quiz. | "The Researcher finds facts, chooses a Writer by trust, and a Checker reviews the quiz. The log says why each choice was made." | 7 s |
| 0:35 | Click **Pause** next to the Writer that now has 5 trust. Start another job. Then click **Resume**. | "I can pause one agent. The job goes to the other Writer." | 7 s |
| 0:55 | Start a job, count to three, and click **Stop everything**. Click **Resume the network**. | "One button stops the job and all agents. New jobs are refused until I resume." | Stops at once |
| 1:15 | Window 2: `impersonation` | "A copied name gets a new ID with no trust. Forged and repeated messages are refused. The victim keeps its 55." | 7 s |
| 1:30 | Window 2: `fake_reviews` | "Sixteen fake five-star reviews, and none is accepted. Reviews need a shared, finished job, and they never change trust." | 7 s |
| 1:45 | Window 2: `bad_work`, then go back to the page | See below | 53 to 60 s |
| 2:50 | Show `RESULT: BLOCKED` | "It went from 50 to 10 and lost its place. We attacked our own network, and fixed what got through." | |

The three attack commands, for window 2:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 impersonation
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 fake_reviews
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\attack.ps1 bad_work
```

## While bad work runs

Stay on the page and point at these as they appear:

1. **Rival-Writer** in the agents list. It starts at 50 trust, so the network has a reason to choose it.
2. **Its trust falling** to 40, 30, 20 and 10, one failed quiz at a time.
3. **The reason in the log**, such as `filled_gap_is_not_the_quote`: the quote was real, but it did not prove the answer. "This one used to get through. Now a question must be a gap in its own quote." The third quiz hides words such as "the" and gets `answer_is_filler`.
4. **The honest Writer** finishing each job, so readers still get a good quiz.
5. **The log check** above the log, which would name an edited entry.

If there is time left, name a limit: "A dull gap with real chapter words still passes."

If a judge asks what else the code refuses: a gap that hides only filler words (`answer_is_filler`), an option with a word that is not in the chapter (`option_not_from_chapter`), and a question with an extra field (`unknown_field`).

## If something goes wrong

- **The network must be resumed** before the attacks, or they give `NO RESULT`.
- **Do not start a job in the first few seconds after bad work.** The rival may still look online. In one rehearsal it was offered the job and did not answer, so the job took 18 seconds instead of about 6.
- **The three seconds before the stop matter.** A job takes about 7 seconds, so a late click finds it finished. Just start another one.
- **Do not set `ATN_MOCK_SECONDS` for the demo.** It gives more time to stop a job, but it also makes bad work slower.
- **Keep mock mode on.** The free LLM plan has a small daily limit.

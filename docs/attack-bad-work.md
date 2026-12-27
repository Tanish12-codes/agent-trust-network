# Attack: bad work

The script is `attacks/bad_work.py`. With the network and its agents running, use `scripts\attack.ps1 bad_work`.

## Goal

The attacker accepts a task and hands in wrong work as if it were done. It wants the bad quiz published and its reputation kept.

## Setup

- The attacker is a Writer called Rival-Writer. The operator approves it first, so it starts with 50 trust. This is the harder case: the network has a reason to choose it, and it has trust to lose.
- It competes with the honest Writers for real jobs, using the same messages as any agent. The operator key only creates the jobs and the approval.

## What it tries

| Order | Cheat | Expected result |
|---|---|---|
| Job 1 | Wrong answers with **real quotes that do not answer the question** | Published. This is the known limit below. |
| Later jobs | Wrong answers with **made-up quotes** | Dropped by the code. The rival loses 10 trust, and another Writer finishes the job. |
| Last job | Nothing: it waits to be invited | The Researcher chooses an honest Writer instead |

The attack repeats made-up quotes until the network stops choosing the rival, for at most 10 jobs. The number of jobs that takes is a real measurement and is printed. Every fifth small job is reserved for a newcomer, so those jobs are counted separately.

An attempt counts as `GOT THROUGH` only if the job is completed with the rival's quiz. All text comes from the server's activity log. If the honest agents are missing or the bad quiz is never checked, there is no result.

## What gets through, and why

The code checks that a quote is a whole, real sentence that contains the answer and no other option. It cannot tell whether that sentence **answers the question**. So a question about one sentence with a quote from another passes, and the rival even gains 5 trust.

- **What helps a little:** the mock Checker noticed the mismatch and raised a concern, which is shown beside the quiz. A real LLM Checker missed almost all misleading questions in our tests, so do not rely on it.
- **Why the concern does not block it:** otherwise a dishonest Checker could sink any honest Writer. The project owner decided that code decides scores and opinions only advise.
- **The cost:** a patient attacker can publish misleading quizzes until a human notices and pauses it on the web page.

## Other limits

- The rival is dropped slowly when it starts with high trust, because each bad job costs only 10.
- A Writer that registers again starts at 0 with no failures. Its made-up quotes are still caught, but it can try again.

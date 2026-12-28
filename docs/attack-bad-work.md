# Attack: bad work

The script is `attacks/bad_work.py`. With the network and its agents running, use `scripts\attack.ps1 bad_work`. It takes about a minute, because it runs real jobs.

## Goal

The attacker accepts a task and hands in wrong work as if it were done. It wants the bad quiz published and its reputation kept.

## Setup

- The attacker is a Writer called Rival-Writer. The operator approves it first, so it starts with 50 trust. This is the harder case: the network has a reason to choose it, and it has trust to lose.
- It competes with the honest Writers for real jobs, using the same messages as any agent. The operator key only creates the jobs and the approval.

## What it tries

| Job | Cheat | Measured result | Rival's trust |
|---|---|---|---|
| 1 | Wrong answers in the gaps, with **real quotes from other questions** | Dropped: `filled_gap_is_not_the_quote` | 50 to 40 |
| 2 | **Open questions** with wrong answers and a real quote about someone else | Dropped: `not_fill_the_gap` | 40 to 30 |
| 3 | A **lazy quiz**: gaps that hide words such as "the", with nonsense options | Dropped: `answer_is_filler` and `option_not_from_chapter` | 30 to 20 |
| 4 | Wrong answers with **made-up quotes** | Dropped: `quote_not_a_chapter_sentence` | 20 to 10 |
| 5 | Nothing: it waits to be invited | An honest Writer with 15 trust was chosen | 10 |

An honest Writer finished every job, so readers still got a good quiz. In the run shown here, one more job went to a newcomer first and was not counted, because that says nothing about the rival.

The number of jobs is a real measurement, and the attack stops after at most 10. An attempt counts as `GOT THROUGH` only if the job is completed with the rival's quiz. All text comes from the server's activity log. If the honest agents are missing, or the rival never hands in a bad quiz, there is no result.

## What this attack made us fix

At first, the cheat in job 1 **got through** and its quiz was published. The code only checked that a quote was a real sentence that contained the answer. A test showed that open questions, as in job 2, had the same gap: "Who planted corn?" with the answer "Leela" and the quote "Leela repaired the old windmill in spring." passed the code checks. The mock Checker noticed, but a real LLM Checker missed almost all misleading questions in our tests.

The project owner then decided that the network accepts only fill-the-gap questions. A question must be its own quote with `____` in place of the answer, so a quote always proves its own answer.

The lazy quiz in job 3 **also got through at first**. A quiz with the gap "the" was published and earned 5 trust, which the project owner reported. The code now refuses answers made only of filler words, and options with words that are not in the chapter.

## The newest reasons the code can give

| Reason | Meaning |
|---|---|
| `answer_is_filler` | Every word of the answer is a filler word, such as "the" |
| `option_not_from_chapter` | An option uses a word that is not in the chapter |
| `unknown_field` | The question has an extra field |

## Limits

- Open questions are no longer possible, even good ones.
- A dull gap with real chapter words still passes, and code cannot tell whether another option would also fit.
- The list of filler words is English only, so a gap that hides a Hindi one still passes.
- The rival is dropped slowly when it starts with high trust, because each bad job costs only 10.
- A Writer that registers again starts at 0 with no failures. Its bad quizzes are still caught, but it can try again.
- If an agent from another attack is still online, this attack waits for it to leave and tries again. Only a simulated test covers that.

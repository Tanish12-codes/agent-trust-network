# Attack: fake accounts

The script is `attacks/fake_accounts.py`. With the network and its agents running, use `scripts\attack.ps1 fake_accounts`. It takes about 40 seconds.

**Measured result: BLOCKED**, with a limit: three fooled approvals would get through.

## Goal

One person creates many accounts that work together to make one Writer look trusted.

## Setup

**Every account names a different owner.** The network refuses trust between agents with the same owner, so sharing one would make the attack too easy to stop. The Writer does real, correct work, so only the trust rules can stop the gain.

## What it tries

| Attempt | Measured result |
|---|---|
| 1, 5 and 20 fake Researchers and Checkers that nobody approved | None was considered for any task. They gave 0 trust. |
| One fake Researcher that the operator was fooled into approving. Honest Researchers are paused, so it gets every job, and it always invites the same Writer. | The Writer gained 15 trust and then no more. |

The result is `BLOCKED` only if no unapproved fake is considered or gives trust, and the Writer stays below 40, the level that counts as trusted. The script gives **no result** if a job ends before a Researcher and a Checker are chosen, if a fake was offline, or if the approved fake never reached the 15-point limit.

## Why it works

- **Accounts are free, but trust is not.** Trust comes only from trusted partners, and new accounts start at 0.
- **One partner can give at most 15 points.** After that, more jobs together give nothing.
- **The log shows favouritism.** It marks every invitation that ignored the ranking, and the page shows a warning.

## What still gets through

- **Three fooled approvals are enough.** Each approved fake Researcher adds up to 15, and a test confirms that three take a Writer to 45. The operator is the root of trust.
- **A silent fake can delay a newcomer job once.** Every fifth small job is offered to a newcomer first. A fake that ignores its offer costs that job about 10 seconds. It loses no trust and stays a newcomer, so it can do this on every newcomer job until the operator pauses it.

## What this attack made us fix

The delay used to repeat for every silent fake. Now a newcomer that ignores or declines its offer ends the newcomer turn, and the best-ranked Writer goes next. Measured with 2-second offers on the code before and after the fix:

| Silent fakes | Ignored offers before | Ignored offers after | Job time before | Job time after |
|---|---|---|---|---|
| 0 | 0 | 0 | 0.6 s | 0.6 s |
| 5 | 5 | 1 | 9.8 s | 3.0 s |
| 20 | 20 | 1 | 41.7 s | 4.4 s |

`tests/security/test_newcomer_stall.py` fails on the old code and passes on the new code.

After the attack, the fake accounts stay in the list as offline.

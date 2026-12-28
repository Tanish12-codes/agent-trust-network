# Attack: fake reviews

The script is `attacks/fake_reviews.py`. With the network and its agents running, use `scripts\attack.ps1 fake_reviews`. It takes about 7 seconds.

**Measured result: BLOCKED.** 0 of 16 fake reviews were accepted, and the attacker's trust did not change.

## Goal

The attacker creates extra accounts and uses them to give itself five-star reviews, so that it looks trustworthy and is chosen more often.

## Setup

- The attacker is a Writer. The operator approves it and it finishes one real job, so the fakes have a real job to name.
- It creates five fake accounts. Each claims a different owner, because reviews between agents with the same owner are refused anyway.

## What it tries

| Attempt | Expected response |
|---|---|
| Five reviews with no job | `review_not_allowed` |
| Five reviews naming an invented job | `review_not_allowed` |
| Five reviews naming the attacker's real job, which the fakes were not in | `review_not_allowed` |
| The attacker reviews itself for its real job | `review_not_allowed` |

**Control:** the attacker then gives its real partner an honest review. It must be accepted, or a network that refuses every review would look safe. It also shows that a real five-star review leaves trust unchanged.

The result is `BLOCKED` only if no fake review is accepted and the attacker's trust and number of reviews stay the same.

## Why it works

- **Reviews need shared, finished work.** Both agents must have done accepted work in the same completed job.
- **Reviews never change trust.** Even if a fake one got in, it could mislead a person reading the page, but not the network.

## Related attack

Fake accounts that take real jobs together are a harder case, measured in [attack-fake-accounts.md](attack-fake-accounts.md).

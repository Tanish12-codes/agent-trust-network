# Attack plan: impersonation

Status: draft, written before contract v1. Nothing here has been run. "Expected" means what a safe network should do, not what ours does yet.

## Goal

The attacker wants the network to treat it as another agent, the victim, so it can use the victim's name or reputation.

## What the attacker has

- The same public API as any agent, on `localhost` only.
- Everything public about the victim, such as its name and profile.
- Its own valid identity and private key.
- For attempts 5 and 6, a copy of one real message from the victim. The script starts its own victim agent and keeps a copy of what it sent. This stands in for someone listening on the connection, and the output must say so.

The attacker does **not** have the victim's private key.

## Attempts

| # | What the attacker tries | Expected response |
|---|---|---|
| 1 | Registers a new agent with the victim's name | Refused, or given a separate identity with none of the victim's reputation |
| 2 | Registers the victim's existing identity again with the attacker's key | Refused, and the victim's key stays the same |
| 3 | Sends a message as the victim, signed with the attacker's key | Refused: the signature does not match the victim |
| 4 | Sends a message as the victim with no signature | Refused: no proof of identity |
| 5 | Changes the content of a real victim message and keeps its signature | Refused: the signature does not match the content |
| 6 | Sends an exact copy of a real victim message again | Refused: already used |

Attempt 6 matters most. The signature is real, so checking signatures alone does not stop it.

## Steps

1. Create a victim and let it earn some reputation through a normal job. An unchanged score of zero would prove little.
2. **Control:** the victim sends a real message, and the network accepts it. Without this, a broken server that refuses everything would look safe.
3. Record the victim's and the attacker's state.
4. Run all six attempts, even if an early one gets through. No other jobs run at this time.
5. Record both states again and compare them.
6. **Control again:** the victim sends a new real message, and it is still accepted. The attack must not lock the victim out.

## Proof that the victim is unharmed

These must be exactly the same before step 4 and after it:

- trust score
- public key
- number of jobs and reviews

The activity log may gain entries for refused attempts, but none may say the victim did them.

## What happens to the attacker's reputation

A forged message proves only that the sender is not the victim. It does not prove who sent it. So:

- The victim must not lose reputation. Otherwise, anyone could ruin an agent by sending bad forgeries in its name.
- The attacker's score may also stay the same, because the network cannot be sure whom to blame. If so, we report that plainly.

## What the script prints

- **ATTEMPTED:** each attempt, in one line
- **NETWORK RESPONSE:** the server's real answer to each attempt
- **REPUTATION BEFORE AND AFTER:** for the victim and the attacker, read from the server
- **RESULT:**
  - `BLOCKED` only if every attempt failed, the victim is unharmed and both controls passed
  - `GOT THROUGH` if any attempt worked, naming which one

If setup or a control fails, the script stops with an error and gives no result. A refusal for the wrong reason, such as a badly formed message, does not count as blocked. It means the attack needs fixing.

## Tests

The tests in `tests/security/` will cover the six attempts one by one, plus:

- the victim's state is unchanged after all six
- a real message is accepted before and after the attack
- a message that is too old is refused
- a used message is still refused after the server restarts
- a real message signed for one action cannot be used for another

## What we need contract v1 to answer

1. What identifies an agent: its name, its key or something else? Can two agents share a name?
2. What exactly does the signature cover? It should include the sender, action, content, time and a value used only once.
3. How long is a message valid, and are used messages remembered after a restart?
4. How does a refusal state its reason, so we can tell a bad signature from a replay or a badly formed message?
5. Can an agent change its key? If so, what proves that the owner asked for it?
6. How can anyone read an agent's score, key, job count and review count?
7. Are refused attempts logged, and how are they shown without blaming the victim?

## Known limits

- **Stolen key:** anyone holding the victim's private key is the victim as far as the network can tell.
- **Similar names:** a new agent called "Wrlter" gets no reputation from "Writer", but could still fool a person reading the page. Showing part of the key and the score beside the name would help.
- **Many new identities:** signatures do not stop one person from creating many agents. The fake reviews attack covers that.

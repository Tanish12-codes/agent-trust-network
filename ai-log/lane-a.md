# AI log: Lane A

Updated as things happen. "Owner" is the project owner, who makes the decisions.

## Step 0: decisions (27 Dec)

**AI assistant used for:** running the owner's setup script, laying out options and trade-offs, and drafting the protections below.

### Decision 2: where agents run

- **Options:** separate processes that poll the server, separate processes with their own web servers, or one process.
- **Owner chose:** separate processes that poll, each with its own private key. The AI assistant had suggested the same.
- **Owner's reason:** each agent has its own process and key, and the server controls stops and logs activity.
- **AI challenged:** "logs all activity" is too strong, because the server cannot see inside an agent's process. Suggested wording: every message and result must pass through the server, so it can log each one and refuse it after a stop.
- **Fallback from the owner's plan:** if this is not working by 11 PM (later moved to 12:15 AM), use one process and list the limitation.

### Decision 3: who leads the task

- **Options:** a central coordinator, agents finding their own partners, or open bidding.
- **Owner chose:** agents find partners. The Researcher picks and invites a Writer, and the network assigns the Checker. The AI assistant had suggested the same.
- **Owner's reason:** the task asks for agents to find the right partner, and it avoids collusion.
- **AI challenged:** finding partners does not prevent collusion by itself. The network-assigned Checker makes it harder, and the code-decided score means a friendly Checker cannot raise a result.
- **Owner asked:** how does the Researcher choose between two Writers with the same skill?
- **AI proposed, owner approved:** highest trust, then fewest active jobs, then the lowest hash of job ID and agent ID.

### Decision: storage

- **Owner decided:** private keys and the database stay outside OneDrive. The AI assistant raised the risk that syncing could upload keys and lock the database.

### Decisions 4 to 6

The owner approved all three AI assistant suggestions. No separate reason was given.

- **Decision 4, trust:** start at 50, need 40 to be chosen, +5 for a completed job, -10 for failed work, -5 for accepting and not delivering. Gains are limited to three jobs per pair and none for the same owner. Reviews are shown but never change trust. Not chosen: a flat score, or one weighted by the partner's trust.
- **Decision 5, stop:** agents cancel the running call and the server refuses late results. Not chosen: letting calls finish, or killing the process.
- **Decision 6, bonus:** a log where each entry includes the previous entry's hash, built only after steps 1 to 5 work. The idea came from the AI assistant.

### Contract v1

- **AI assistant used for:** drafting `CONTRACT.md` v1 and a worked signing example.
- **From Lane B's request B-001:** stricter quiz rules, because eight bad quizzes passed the first version. A throwaway prototype of the new wording rejected seven. The eighth, a real sentence that does not answer the question, is listed as a known limit.
- **Owner approved v1,** including six choices the AI assistant made while drafting: only the operator creates jobs, pauses and stops; a failed quiz goes to another Writer, up to three attempts; the Checker loses trust if its report disagrees with the code; gains arrive only when a job completes; profiles are locked; `.env` stays outside OneDrive.
- **Plan change approved by the owner:** the check on whether separate processes work moves from 11 PM to 12:15 AM, because coding had not started by 10:50 PM.

### Protections the owner asked for

The owner named these four risks. The AI assistant proposed the designs. None is built yet.

- **Replay:** sign the sender, recipient, action, job, time, one-time ID and content. Reject old messages and reused IDs, even after a restart.
- **Stop mid-work:** hold step results privately. Publish the quiz in one final transaction, only if every step passed and nothing was stopped.
- **Race conditions:** a state change succeeds only from the expected state. One claim per task and one trust change per agent per job. If a stop and a result collide, the first to commit wins, but a stopped job never publishes.
- **Fallbacks:** a silent agent's claim expires and its late result is rejected. If the LLM fails, use mock mode and log it as mock. An agent that loses the server drops its work.

### Known limits

- Signing is not encryption: a copied message cannot be accepted twice, but it can be read.
- On one laptop under one Windows user, one agent could read another's key file.

### Corrections from the owner

- The AI assistant planned to write this log later, with the contract commit. The owner told it to log designs and corrections as they happen.
- The owner asked to speed up Decisions 4 to 6, so they are being put together instead of one at a time.

### Open

- The owner still has to merge contract v1 to `main`. Then build step 1 starts.

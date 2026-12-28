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

- **Decision 4, trust (replaced later, see the review findings):** start at 50, need 40 to be chosen, +5 for a completed job, -10 for failed work, -5 for accepting and not delivering. Gains are limited to three jobs per pair and none for the same owner. Reviews are shown but never change trust. Not chosen: a flat score, or one weighted by the partner's trust.
- **Decision 5, stop:** agents cancel the running call and the server refuses late results. Not chosen: letting calls finish, or killing the process.
- **Decision 6, bonus:** a log where each entry includes the previous entry's hash, built only after steps 1 to 5 work. The idea came from the AI assistant.

### Contract v1

- **AI assistant used for:** drafting `CONTRACT.md` v1 and a worked signing example.
- **From Lane B's request B-001:** stricter quiz rules, because eight bad quizzes passed the first version. A throwaway prototype of the new wording rejected seven. The eighth, a real sentence that does not answer the question, is listed as a known limit.
- **Owner approved v1,** including six choices the AI assistant made while drafting: only the operator creates jobs, pauses and stops; a failed quiz goes to another Writer, up to three attempts; the Checker loses trust if its report disagrees with the code; gains arrive only when a job completes; profiles are locked; `.env` stays outside OneDrive.
- **Plan change approved by the owner:** the check on whether separate processes work moves from 11 PM to 12:15 AM, because coding had not started by 10:50 PM.

### Protections the owner asked for

The owner named these four risks. The AI assistant proposed the designs. Only replay protection is built so far (step 1).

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

- **Checker penalty:** the AI assistant's rule took 10 trust from a Checker whenever it disagreed with the code. The owner pointed out that a Checker which fails a quiz the code passed may have caught something the code cannot see, so it should not be penalised. Contract v1.1 now penalises a Checker only for passing a quiz that the code failed.
- **AI got wrong, found while making that fix:** contract v1 did not let the same Checker check a second attempt, so with one Checker every retry would have failed. Fixed in v1.1.

## Step 1: signed identity, registry and profiles (27 Dec)

- **AI assistant used for:** writing the code and tests, and running the server with two agents as separate processes.
- **AI got wrong:** its first tests still passed when the check that an ID matches its key was removed. It found this by removing protections on purpose, then added the missing test.

### Owner's review findings (27 Dec, 23:15)

- **Changed because of the review:** the first version rebuilt the JSON before checking a signature. The signature now covers the exact text sent.
- **Already correct, but not tested:** the signature is checked before the nonce is saved. A test now guards that order.
- **Added to the contract:** data Lane B needs for its measurements, and a rule that an old resume sent again cannot undo a newer stop.
- **Weakness in Decision 4, which the AI assistant had suggested:** a calculation shows one attacker Writer with 20 fake partners reaching 100 trust, and a bad agent at 30 gaining 20 by registering again.
- **Decision 4 changed by the owner:** trust starts at 0 for each skill, only trusted partners can give it, and one partner can give at most 15 points. The same calculation gives an attacker with 20 fake partners 0, or 15 with one dishonest trusted partner. These are calculations, not test results.
- **Owner's reason:** registering again gives no benefit, and fake accounts do not help each other.
- **Limit the AI assistant pointed out:** a bad Writer that registers again gains no trust, but it does lose its failure count and can get newcomer jobs again.
- **Owner approved:** 0 trust for a Checker that raises concerns about a quiz the code passed. The AI assistant had chosen 0 instead of +5, so that always answering "fail" earns nothing.

## Step 2: discovery with a rival Writer (27 Dec)

- **AI assistant used for:** writing the job, approval, ranking and agent code with tests, and running the server, one Researcher and two Writers as separate processes.
- **AI got wrong:** in its first agent loop, a Researcher whose chosen Writer had just gone offline never tried again. It noticed this while reviewing the code and fixed it. No automated test covers this yet.
- **AI changed while building:** it had told the owner that agents cannot game the tie-break. That only holds if job IDs cannot be guessed, so real job IDs are random.

### Process change by the owner (27 Dec, after step 2)

- The owner now lets the AI assistant commit, merge `main` and push without asking each time, as long as all tests pass. The owner reviews on GitHub.

## Step 3: the three-agent job (27 Dec)

- **AI assistant used for:** writing, checking, publishing and basic trust changes, all in mock mode, with tests. It also ran two jobs with a server and four agents as separate processes.
- **Gap closed:** a test now runs the real agent loops through a whole job. Step 2 had no automated test for them.
- **Worth showing:** Lane B's cheat that code cannot catch ("Who planted corn?", "Leela") passes the verifier, but the mock Checker raises a concern about it. This is the owner's point about a sharp Checker, now covered by a test.

## Step 4a: trust limits and reviews (27 Dec)

- **AI assistant used for:** writing the partner limits and reviews, with tests.
- **Limit of the evidence:** the test with 20 fake partners puts finished jobs straight into the database. Lane B still has to measure this through the public API.
- **AI got wrong:** one new test sometimes failed, because it assumed which Writer would be listed first. The test run after merging caught it before the push.

## Step 5: pause and stop (27 Dec)

- **AI assistant used for:** writing pause, stop and resume with tests, and measuring them live.
- **Measured:** 8 stops against a separate agent process in the middle of its work. The agent reported halting 449 to 749 ms after the stop, and nothing was accepted after any stop. The work was a mock wait, not a real LLM call.
- **AI decision to check:** this was built before newcomer jobs, because the owner's cut order never cuts stop.

## Step 4b: newcomer jobs (28 Dec)

- **AI assistant used for:** writing the rule that every fifth small job goes to a new Writer first, with tests.

## Step 6: real LLM calls with mock fallback (28 Dec)

- **AI assistant used for:** reading the providers' current documentation, and writing the calls, the fallback and the tests.
- **Not verified:** no real provider has been called yet, because no API key was available. The tests use a fake provider.
- **AI got wrong:** a rejected question from the LLM could also knock out a good question with the same wording. A new test caught it.
- **AI got wrong:** a failed edit left the agent loop broken for one test run. The tests caught it before anything was committed.

## Step 7: tamper-evident log (28 Dec)

- **AI assistant used for:** building the bonus from Decision 6, which was the AI assistant's idea, after steps 1 to 5 worked.
- **Limit:** it cannot expose the newest events being cut off, or someone with the database rebuilding the whole chain.

## Real LLM runs (28 Dec, after the project owner added a Groq key)

- **Owner asked:** are LLM outputs messy, and what happens when no newcomer is available?
- **Outputs:** clean. In 5 jobs, every published quote was a real sentence of the chapter. One quiz still had a misleading question: "What do the villagers gather to plan each spring?", marked "the stone bridge".
- **Newcomers:** with none available, the job goes to the best Writer. This was already built and tested.
- **Found by the real run:** 2 of the first 6 calls fell back to mock mode, one on HTTP 400 and one on the rate limit. The fake provider in the tests had not shown this. Fixed by trying again and asking the model to think less, because thinking used most of the tokens. The next 9 calls all worked.
- **Tried and rejected:** a Checker that answers the quiz without seeing the marked answers. On a quiz with 3 planted mistakes, neither it, more thinking, nor a larger model caught them reliably. The simpler Checker stayed.
- **Known limit:** neither the code nor the LLM reliably catches a misleading question with a real quote.
- **Stop with real calls:** in 8 tries, the answer came back before the agent's next poll, and the network refused it every time. Cancelling in the middle of a call is tested only with a fake provider.
- **AI got wrong:** the first version of that measurement stopped the network before the agent had started working, so it proved nothing. It was corrected and run again.

## Trust formula confirmed for Lane B (28 Dec)

- **Owner decided:** the trust formula in section 7 of the contract is confirmed, and Lane B may build and run the fake accounts attack.
- **AI assistant used for:** passing this confirmation to the Lane B session.

## Silent newcomers (28 Dec)

- **Found by Lane B's attack:** silent newcomers could each delay a newcomer job in turn (B-013).
- **AI got wrong:** the first version counted only accepted attempts, so an ignored offer kept the newcomer turn open. The tests only covered a newcomer that did bad work.
- **Owner decided:** a newcomer that declines or ignores its offer loses its turn for that job.
- **Owner asked:** what if a newcomer ignores the system completely? There is now a test for ignoring, declining, and accepting without delivering.
- **Known limit:** ignoring offers costs no trust, so the same agent can waste one offer on every newcomer job until the operator pauses it.
- **AI got wrong:** deadlines were rounded down to a whole second, so a 1 second offer could last 44 milliseconds and a 10 second one about 9 seconds. Found because Lane B's test failed at random. Its cause was traced in the event log instead of running the test again until it passed.

## Final fixes (28 Dec, after the two lanes ended)

- **Owner found:** the bad work attack printed BLOCKED with no bad quiz handed in when it ran straight after the impersonation attack. It now waits and tries again, or gives no result.
- **Suggested by AI, owner's decision:** accept only fill-the-gap questions, after misleading quizzes had got through. Lane B's session built the rule in the verifier, and this one changed the agents, the attack and the contract.
- **Owner decided:** refuse jobs that a chapter cannot support, and limit how many facts a Researcher sends.
- **AI got wrong:** its first version of the shorter message format broke a test that sends invalid text on purpose. The code was changed, not the test.
- **AI got wrong:** two of its examples for chapters that are too small, or just big enough, did not follow the owner's rule. The examples were corrected, not the rule.
- **Not relaxed:** the stop test missed its 2 second limit by 45 milliseconds while 8 test files ran at once. It passed alone, twice. Fewer files now run together, and the limit is unchanged.
- **Real results:** all four attacks were blocked, one after another on an empty database. Three Groq jobs used the LLM for all 9 results.
- **Not tested live:** the attack's new wait and retry. In the real run the leftover agent timed out and the rival was asked second, so it was not needed.
- **Bonus:** the owner chose to name the tamper-evident log, which was the AI assistant's idea.

## Last fixes (28 Dec, after the first final push)

- **Owner reported:** a quiz with the gap "the" and nonsense options was published and earned trust. Three different Hindi words compared as equal. One bad server reply could end an agent, and then the whole network. The owner decided the rules for all three fixes.
- **Used for:** the fixes and their tests. Each test was written first and seen to fail. A second session wrote the rule that an attack gives no result after a server error.
- **Changed tests:** 49 verifier and attack tests needed new example options, as the owner predicted. Only the live bad work test needed more, because the attack has a new cheat. The owner was told before it was changed.
- **AI got wrong:** its first test for handing work in again expected two submits. If the server already has the work, the agent may rightly stop after one. The test now checks the log and the trust score.
- **Corrected in this log:** the entry above first called the fill-the-gap rule the owner's idea. The owner then said that the AI assistant suggested it and the owner chose it.
- **Real results:** all four attacks were blocked, one after another on a new network. The rival went from 50 to 10.
- **Real LLM:** in three Groq jobs, 8 of 9 results came from the LLM. One quiz fell back to mock mode, because none of its questions passed the checks. Five more direct tries all worked, so the instructions were left as they are. The reason for that one failure was not recorded.

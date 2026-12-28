# AI log: Lane B

An AI assistant writes code and tests from the project owner's instructions. This log is updated as each decision or correction happens, not at the end.

## Design set by the project owner

- Attacks use only the public HTTP API, with no database access or special server mode, and run only on `localhost`.
- Each attack prints what was attempted, the network's response, reputation before and after, and the result, all from real server responses.
- An attack that gets through is reported. Tests and attacks are never weakened to get a pass.
- The fake reviews attack has two versions: reviews with no job behind them, then fake accounts giving each other jobs.
- The bad work attack is a rival Writer that returns wrong answers with made-up quotes.
- Everything must run on Windows in mock mode with no API key.
- If time runs short, keep all three attacks and simplify the web page first.

## Step 1: verifier

- **Used for:** writing `verifier/` and its tests from contract v0.
- **AI got wrong:** it said the test tools were ready after checking only their version numbers. The first run failed because the installed `pytest-asyncio` 0.26.0 does not work with pytest 9.2.0. Tests now run with that plugin switched off.
- **Owner changed:** the AI proposed building the verifier first and the cheat tests after a pause. The owner had both done together, still as two commits.
- **Owner corrected:** the AI's log left out the owner's designs and corrections. The owner asked for them to be recorded as they happen.
- **Owner's idea:** check whether a very short quote or a repeated question could cheat the v0 rules. Tests confirmed that both can.
- **Used for:** finding more cheats that beat the v0 rules, and drafting request B-001.
- **AI got wrong:** it first proposed a minimum and maximum quote length. While writing the tests it found that trimming a real quote still beat that, so B-001 asks for one whole sentence instead.
- **Still open:** a real sentence that does not answer the question passes every rule in B-001.

## Step 2: attack plans while waiting for contract v1

- **Used for:** drafting `docs/attack-impersonation.md`.
- **Owner's rule:** the plan names no endpoints or message formats, because contract v1 is not agreed yet.

## Step 3: verifier for contract v1

- **Owner decided:** start the contract v1 work now, while v1 was on `lane-a` but not yet merged to `main`. Later the owner put the verifier first, because the three-agent job needs it.
- **Used for:** updating the verifier to the v1 rules in request B-001.
- **Test changes:** the old good quotes were only parts of sentences, so they were replaced with whole sentences to match v1. Seven expected-failure markers were removed because v1 stops those cheats. The eighth stays as a known limit.

## Step 4: impersonation attack

- **Used for:** writing the impersonation attack, its shared helpers and its tests.
- **Check on the attack itself:** it is also run against a server with no defences, where it must report GOT THROUGH.
- **Owner approved:** contract v1.1.
- **Owner changed:** the exact text sent is now signed, so the attack and its tests were moved to the new message format.
- **Owner's limit:** do not claim that the victim's earned trust is protected until jobs work. The attack prints this as a note.
- **Owner's limit:** do not start the fake accounts attack until the new trust formula is confirmed.
- **AI got wrong:** a stray quote in the attack's note text stopped the script and its tests from loading. The next test run caught it.
- **Owner changed:** the AI no longer waits for approval before each commit, push or update of `main`. It commits after tests pass, and the owner reviews on GitHub.

## Step 5: start script

- **Used for:** writing the scripts that install, start and stop the network and run an attack, plus `.env.example` and a first `README.md`.
- **Design choice by AI:** first trusted agents are approved by the ID made from their key, not by name, because anyone can register any name.
- **AI got wrong:** its first Ctrl+C test reported that the script did not stop. The test itself was blocking Ctrl+C. With that fixed, all processes stop.

## Impersonation attack: a victim with trust

- **Changed:** the operator now approves the victim first, so it holds 50 trust that could be stolen. Before, the attack compared 0 with 0, which proved little. This is still not trust earned from jobs, and the output says so.

## Step 6: bad work attack

- **Used for:** writing the attack, its document, and a test network with a real server and four real agents.
- **Owner's design, used here:** a rival Writer returns wrong answers with made-up quotes.
- **AI added:** a first attempt with real quotes that do not answer the question. It gets through, and the result is reported as GOT THROUGH.
- **AI got wrong:** the first `README.md` was already out of date when pushed, because Lane A's job step landed at the same time. Fixed here.

## Impersonation attack: trust earned from a job

- **Changed:** the victim now finishes a real job before the attack, so the owner's earlier limit on claims about earned trust is met. The job code moved to `attacks/work.py`, which the bad work attack shares.

## Step 7: fake reviews attack, first version

- **Used for:** writing the attack, its document and its tests.
- **Owner's design, used here:** reviews with no job behind them come first, and fake accounts that give each other jobs come second.
- **Waiting for the owner:** the second version starts only when the owner confirms the new trust formula.

## Bad work attack: newcomer jobs

- **Fixed:** newcomer jobs, which Lane A added after the attack was written, would have made it report too few jobs before the rival was dropped. They are now counted separately.

## Step 8: stop and trust tests

- **Used for:** tests that stop or pause the network during real work, including a hostile Writer that hands in its work anyway.
- **AI got wrong:** two tests failed because they stopped the network before the agent had started its accepted task, so there was nothing to halt. The test was fixed, not the network.

## Step 9: web page

- **Used for:** writing the page in plain HTML, CSS and JavaScript, and checking it in a browser with a real job, a pause, a stop and a resume.
- **Security check:** an agent whose name and owner contained script code joined the network. The page showed both as plain text and ran nothing.
- **Owner's rule, used here:** attack buttons only if the contract has an endpoint for them. It has none, so the page shows the commands.
- **AI got wrong:** it guessed the times of three handoff entries instead of reading the clock. They were corrected.
- **Added:** a line that shows whether the activity log was edited. It was checked by changing one entry in a test database, and the page named that entry.

## Step 10: proposal draft

- **Used for:** a first draft of `docs/proposal.md`. Its results come from real runs of the attacks. The attack that got through and the one not measured yet are both listed.
- **Still open:** the owner has not edited it yet.

## Stop tests: one was unreliable

- **AI got wrong:** a halt test waited a fixed half second for an agent to start its work. On a busy computer that was too short, and the test failed. It now waits until the agent has really started. The network was not at fault.

## Fake accounts attack

- **Owner's decisions:** confirmed the trust formula in contract section 7, asked for a different owner name on every fake account, and asked for further suggestions.
- **Used for:** the attack with 1, 5 and 20 accounts, plus a harder case where the operator is fooled into approving a fake Researcher.
- **Found:** three fooled approvals are enough to make a Writer trusted, and silent fakes can delay a newcomer job. Both are reported, not hidden.
- **AI suggested and added:** the page warns when a Researcher ignores the ranking.
- **AI got wrong:** the README and proposal implied that the Checker reliably warns about misleading questions. That was only seen in mock mode. Lane A found that a real LLM Checker missed almost all of them, so the text now says so.
- **Owner's decision:** a newcomer that ignores or declines its offer ends the newcomer turn, so silent accounts cannot keep delaying a job.
- **AI got wrong:** its first measurement of the delay invited the first Writer in the list instead of the best-ranked one, so the figure in B-013 was not fair. It was noticed because a result after the fix made no sense. The delay was measured again on the old and new code.
- **Result of the owner's rule:** with 20 silent fakes, ignored offers fell from 20 to 1 per job.

## No false BLOCKED

- **Asked for:** the owner's final plan says an attack must never print BLOCKED if it did not really run. Lane A noticed three such cases.
- **Used for:** checking those three and finding four more. Tests were written first, and all of them failed on the old code.
- **AI got wrong:** in its first fix, the check that fakes were still online after a job first brought them back online, so it proved nothing. Now it only looks.

## Fill-the-gap rule

- **AI suggested, owner chose:** the network accepts only fill-the-gap questions, so a real quote that does not answer its question is now rejected.
- **Used for:** the verifier rule, with tests written first. The old expected failure is now a normal test.
- **AI got wrong:** its first version filled every gap before comparing. A question with 200,000 gaps took 10 seconds, so an attacker could have slowed the server. It now stops at the first difference.

## Final documents

- **Owner's decision:** approved pushing the combined code to main, after checking the fixes.
- **Used for:** the README, the attack pages and the 3-minute demo script. The results come from real runs in mock mode, and the demo was rehearsed on a new network.
- **Found while rehearsing:** a job started right after the bad work attack was offered to the idle rival, and took 18 seconds instead of 6. The demo now runs that attack last.
- **Replaced:** the earlier bad work result (55 to 15, and misleading questions getting through). It was true before the fill-the-gap rule.

## Server errors and late document changes

- **Owner's decision:** an attack that gets a server error must report NO RESULT, never BLOCKED.
- **Used for:** that check, with tests written first, and new README limits and Mac and Linux steps.
- **Not tested:** the Mac and Linux steps. No such computer was available, and the README says so.
- **Used for:** the final results in the README, the bad work page and the demo script. They were checked on a separate copy of the final code: all tests passed, and the demo was rehearsed again.
- **Found while checking:** the list of filler words is English only, so a gap that hides a Hindi filler word still passes. It is written down as a limit.

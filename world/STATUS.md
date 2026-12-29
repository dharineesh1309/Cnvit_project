# Security hardening (in progress, sanjay/sqlite-security-hardening)

- Active SQLite connections now protect their sandbox files from eviction. Expired handles fail instead of recreating deleted databases.
- Lookups report an error when results exceed the limit, so a partial result cannot be mistaken for complete evidence. Narrow the query or time range.
- Reject amounts outside SQLite's signed 64-bit range and handle timestamp conversion overflow.
- Alert delivery reserves a slot in a short transaction, performs network I/O without the write lock, and records the outcome. An interrupted pending delivery needs review to avoid duplicate sends.
- Handle missing device-owner records in the access scan.
- Regression tests are in world/tests/test_security_boundaries.py. Full suite: 181 passed, 1 dependency deprecation warning. Working-tree paths pass Sanjay lane validation.

# Status: Sanjay (world/)

**Done:** In progress: SQLite-backed first borrowed-login case with nine read-only lookups, private sandbox, create/approve steps and simulated actions. Seed expanded to 25 employees, 30 accounts, 25 devices, 12 suppliers, 60 payments and two weeks of activity. Borrowed login, leaver account and innocent shared desk have focused rule checks.

**Doing now:** Stage 2 A to C are merged. The live AI red-team path still needs a working key.

**Needs from others:** -

**Changed from the brief** (what, why it is stronger, how it was checked): First slice includes the nine lookup shapes and create/approve sandbox path alongside the story, so the existing contract journey can run against SQLite. The seed upgrades existing databases in place, preserving recorded actions as the demo grows. Checked with contract, focused world, and full pytest runs.

**Evaluation runner:** In progress: writes EvalReport only after every agent run completes, checkpoints a partial run for a later retry, and uses REQUIRE_LLM=1 so a recorded fallback is never counted. A no-result report has generated_at=null. A finished run deletes its checkpoint, and edits to the cases, backend Python files, world/__init__.py or world/seed.py invalidate a partial run. Resume and reset behavior are covered by tests.

**Must work follow-on:** All four fraud moves now write login and system traces, reject unknown or locked accounts and missing rights, and never expose hidden actor identity. Approved alerts use Slack when configured, with a three-second timeout, generic errors, and one-time delivery; otherwise they are explicitly simulated. Checked with focused world tests.

**Exam labels:** In progress: 20 story-labelled payments (9 violations covering all four rules, 8 innocent including suspicious lookalikes, 3 missing-evidence cases). Labels live only in eval/cases.json. Linked records were checked with a fresh sandbox and rules-only investigation; the labels were not changed to fit its verdicts.

**Requested consistency fixes:** Every device lookup now includes `shared`, with only LT-12 true; the second shared-desk story uses LT-12 too. Sandbox steps advance a persisted five-minute clock, and time comparisons normalize to IST. The sandbox cap is 250; SQLite connections close before eviction. Concurrent payment creation uses BEGIN IMMEDIATE. The exam-label test checks labels and payment presence without asserting rule agreement. Checked with focused world tests and the full suite.

**Time-bound fix:** Fraud steps with `at` in year 1 or 9999 now return `ok=False` without writing a payment; overflow during time conversion or clock advance is also rejected. Checked with a focused regression test.

**Trick and messy cases:** (finished by Dharineesh on `hotfix/messy-evidence` while Sanjay's agent was out of usage; the trick cases are Sanjay's idea from 954980b.) A payment note and a message give the AI orders. Six more exam cases use Hinglish and Tamil messages, a nickname, a handover and a door card that failed, which makes 26. Labels were committed before the first scored run.

**No hints in records:** summaries now repeat what the system recorded ("meena.i signed in on LT-09"), never what it means ("approved from her own laptop while away"). Please keep new records that way, or the exam is not fair. Reseeding refreshes old summaries and keeps locks and holds.

**Stage 2 A:** `world/eval/redteam.py` runs ten offline scripted attacks or optional model-proposed attacks in fresh sandboxes, using only `FraudStep` to change the company. It validates plans, counts invalid retries, resumes completed rounds after an AI limit, and requires a live LLM for agent-mode results. No live AI-fraudster result is claimed yet. A later accuracy review found that two shared-desk plans used dates before the sandbox clock, and the split plan judged only its second payment. This branch moves the shared-desk plans to a seeded office day at the current clock and investigates every approved payment. The model now sees its prior steps and rejection reasons when learning from a failed plan. A new real scripted rules-only run on the current seed gives **2 of 10 cleared**, both with the same actor behind maker and approver; the old 3 of 10 report is superseded. The exact steps are in `redteam.json`, and both escapes need backend rule review. Four focused red-team tests and the 171-test full suite passed.

**Seed migration:** Seed version 12 refreshes companies created before the Hinglish and Tamil cases were added. It restores the missing records while retaining actions. A version-11 upgrade test checks both, and the full suite was run against an existing company database.

**Messages in the sandbox (Dharineesh, `hotfix/review-gaps`, 27 Dec):** a message now has a recipient, because the rules only count what the approver told the payment's maker. Sending to yourself or to an unknown person is refused. Checked with a focused test.

**Stage 2 B (merged in PR #28):** The access scan combines maker, supplier-change and approval rights across every active account a person controls; records an expired leave handover that still grants approval; checks leaver accounts against later sessions and payments; and flags possible shared logins only with corroborating leave/door evidence or impossible travel between login places. This is stronger than treating any foreign device as proof of sharing, because shared desks and missing swipes do not become accusations. It returns stable refs and factual evidence, without exposing a hidden actor. Seeded examples cover at least two of each risk plus a revoked handover, inactive leaver account and shared-desk lookalikes. Version 13 migrates earlier databases without losing actions. The 170-test full suite passed on current main; a real scan found six rights risks, two leaver risks and three possible shared logins.
**Stage 2 C (in progress):** `world/eval/stress.py` builds a seeded 500-person, 20,000-payment company in a temporary database, with 100 planted fraud labels kept outside lookup records. The actual `stress.json` run checked all 100 frauds and 100 sampled ordinary payments in rules-only mode: 100 fraud violations, zero ordinary violations, seven ordinary cases needing human review. The report names the sample size; it does not claim all 20,000 verdicts were checked. Thirty varied probes per tool, with three indexes in the temporary stress database, measured a maximum of 5.952 ms, below the 50 ms aim on this machine. The stress database was deleted after the run, and 167 project tests passed. A synthetic repeated-door-time run exposed `backend/rules.py:89` sorting equal-time EvidenceRecords; the generator now records one door entry per person per day. Dharineesh should review that backend edge case separately.

**Approved fixes (Dharineesh, `hotfix/weak-spots`, 27 Dec):** `access_risks(fixed=...)` applies the fixes a person approved, scans again and rolls back, so the shared company and the exam cases never change. A shared login closes on approval, because its old sign-ins stay on record.

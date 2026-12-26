# Status: Sanjay (world/)

**Done:** In progress: SQLite-backed first borrowed-login case with nine read-only lookups, private sandbox, create/approve steps and simulated actions. Seed expanded to 25 employees, 30 accounts, 25 devices, 12 suppliers, 60 payments and two weeks of activity. Borrowed login, leaver account and innocent shared desk have focused rule checks.

**Doing now:** Add messier evidence; live agent evaluation is deferred at Sanjay's request.

**Needs from others:** A working AI key when Sanjay is ready for the live exam. The configured Gemini key returned HTTP 401, so no agent result is counted. Rules-only completed 20/20 against the story labels; this is a real local run, not an agent score.

**Changed from the brief** (what, why it is stronger, how it was checked): First slice includes the nine lookup shapes and create/approve sandbox path alongside the story, so the existing contract journey can run against SQLite. The seed upgrades existing databases in place, preserving recorded actions as the demo grows. Checked with contract, focused world, and full pytest runs.

**Must work follow-on:** All four fraud moves now write login and system traces, reject unknown or locked accounts and missing rights, and never expose hidden actor identity. Approved alerts use Slack when configured, with a three-second timeout, generic errors, and one-time delivery; otherwise they are explicitly simulated. Checked with focused world tests.

**Exam labels:** In progress: 20 story-labelled payments (9 violations covering all four rules, 8 innocent including suspicious lookalikes, 3 missing-evidence cases). Labels live only in eval/cases.json. Linked records were checked with a fresh sandbox and rules-only investigation; the labels were not changed to fit its verdicts.

**Evaluation runner:** In progress: writes EvalReport only after every agent run completes, checkpoints each case for a later retry, and uses REQUIRE_LLM=1 so a recorded fallback is never counted. A no-result report has generated_at=null. Resume behavior is covered by a test.

**Trick cases:** A payment note and an email now attempt to tell the AI to clear violations. They remain untrusted company evidence; both underlying rules-only verdicts are still VIOLATION. Checked with world tests.

# Status: Sanjay (world/)

**Done:** In progress: SQLite-backed first borrowed-login case with nine read-only lookups, private sandbox, create/approve steps and simulated actions. Seed expanded to 25 employees, 30 accounts, 25 devices, 12 suppliers, 60 payments and two weeks of activity. Borrowed login, leaver account and innocent shared desk have focused rule checks.

**Doing now:** Complete the remaining fraud moves and Slack action, then the exam and evaluation runner.

**Needs from others:** Backend agent mode is still rules-only, so no agent evaluation result can be reported yet.

**Changed from the brief** (what, why it is stronger, how it was checked): First slice includes the nine lookup shapes and create/approve sandbox path alongside the story, so the existing contract journey can run against SQLite. The seed upgrades existing databases in place, preserving recorded actions as the demo grows. Checked with contract, focused world, and full pytest runs.

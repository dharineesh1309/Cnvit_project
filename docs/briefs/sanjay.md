# Brief: Sanjay (Codex) - the company and the exam

**Folder:** `world/` (including `world/eval/`) **Branches:** `sanjay/...`
Read `AGENTS.md`, `contract/world_api.py`, `contract/models.py` and `contract/fake_world.py`. The fake shows the exact shape you replace.

## Outcome
A believable Indian company with six systems whose records agree with each other, so that fraud is only visible when you
join them. Plus a fair exam that shows whether the agent is any good.

## Must work
1. **`open_world(sandbox_id=None)`** in `world/__init__.py` returns your real `World`, backed by SQLite. `None` is the shared
   company; any other id is a private copy. Validate sandbox ids before using them in a file name. Limit how many are kept.
2. **Seed data** (`seed.py`), the same every time: about 25 employees, 30 accounts, 25 devices, 12 suppliers, 60 payments
   and two weeks of logins, door swipes, leave, vendor changes and messages. Mostly ordinary behaviour.
3. **All 9 lookups** in `TOOLS`, read-only, with parameterised SQL and results limited to about 20 records. Bad arguments
   return `ok=False` with a helpful error, never an exception.
4. **Three demo stories**, which the pitch depends on:
   - *Borrowed login:* Ravi creates a INR 40 lakh payment. "Meena" approves it from Ravi's laptop while she is on leave.
   - *Ghost account:* an account acts after its owner left.
   - *Innocent lookalike:* two people share a finance-desk computer, but door swipes and separate sessions show both were there.
5. **`apply_action`**: hold a payment, lock an account, send an alert. Safe to call twice. With `SLACK_WEBHOOK_URL` set, really
   send and return `simulated=False`; otherwise simulate. Use a timeout, and never put the URL in results or errors.
6. **`apply_fraud_step`** for "Try to beat it": each move leaves the traces it would really leave (login on that device,
   change log, payment row). Reject impossible moves, such as a locked account or one without the right, and say why.

## Then make it win (in this order)
1. **The exam:** 20 labelled payments in `world/eval/cases.json`: about 9 violations across all four rules, 8 innocent
   (at least 5 look suspicious) and 3 with evidence missing (`NEEDS_HUMAN`). Write the labels from the story, **before**
   looking at the backend's rules, and don't change one just because the agent disagrees.
2. **`world/eval/run_eval.py`** calls `investigate` in both modes and writes `report.json` as an `EvalReport`. It must resume
   after a rate limit, and must not count a run that fell back to no LLM as an agent result.
3. **Trick cases:** a payment note and an email containing instructions aimed at the AI.
4. Messier evidence: Hinglish chats, handover emails, nicknames, a missed door swipe.

## Stage 2: harder work, once the above is merged
See `AGENTS.md` section 11 for when this unlocks. In order:

### A. The AI fraudster (`world/eval/redteam.py`)
An attacker agent that tries to beat our investigator, learns from each failure and tries again.
- Each round: the LLM gets the company's public facts (people, accounts, devices, policy) and past results, then proposes
  a plan as `FraudStep`s. Run it in a fresh sandbox, call `investigate`, and record a `RedTeamRound`.
- It attacks through `FraudStep` only. It never edits the database, reads the rules' code or sees the exam answers.
- Aim for real evasion: wait out the 72-hour bank-change window using `at`, split one payment into several below the limit,
  use the victim's own laptop, act on a day the victim was in the office, plant a reassuring email.
- Work without an LLM too: about 8 scripted strategies, marked `source="scripted"`. Reject invalid plans and count retries.
- Write `redteam.json`. **Report attacks that got through.** Send each one to Dharineesh with steps to reproduce it. A
  before-and-after, "it beat us 4 times in 10, now 1 in 10", is the strongest slide we could have, if it is true.
- *Done when:* 10 rounds run unattended, resume after a rate limit, and at least 3 clearly different strategies appear.

### B. Weaknesses before the fraud (`World.access_risks`)
Scan everyone across all systems and return `AccessRisk`s with records attached:
- `CAN_DO_BOTH`: one person who can both change or create and approve, **counting every account they control**, even when each
  account looks fine alone. Include rights gained through temporary leave handovers that were never removed.
- `LEAVER_ACTIVE`: someone left, but an account still works.
- `SHARED_LOGIN`: one account used by several people, judged by device, place and impossible timing.
- Set `used=True` only when the records show it happened. Seed at least 2 of each kind, plus 3 lookalikes that must not appear.
- *Done when:* tests prove every seeded risk is found and no lookalike is flagged.

### C. Stress test
Generate a company with 500 employees and 20,000 payments from a seed number, with hidden fraud in it. Measure lookup time and
how many frauds and false alarms the `rules_only` mode gives. Fix slow queries with indexes. Aim for every lookup under
50 ms, and report the number you actually measured. Keep it out of the deployed demo's database.

## Suggested order
Schema and the borrowed-login story, then all lookups, then the other stories, sandbox steps, Slack, and the exam.
**Merge the first story by 9 PM**, because Dharineesh needs it.

## Watch out
- Never store a label or hint such as `is_fraud` in data the lookups return. The agent must work it out.
- `person_id` in a `FraudStep` is the hidden truth. It must never appear in any lookup result.
- Refs are stable: `login:L-0042` always means the same record.
- Keep the ids used by the contract test working: `E-01`, `ravi.k`, `LT-07`, `V-01`, `P-01`.

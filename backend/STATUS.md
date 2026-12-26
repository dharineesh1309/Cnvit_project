# Status: Dharineesh (backend/)

**Done:**
- The four rules (`rules.py`), with alerts raised from login, HR, supplier and payment records.
- The AI investigator (`agent.py`): Gemini Flash-Lite, then Groq. It chooses where to look, code checks every request, runs any
  required check it skipped, and the rules give the verdict. Without a key it runs the fixed checklist, labelled `recorded`.
- One run per case: reconnecting or pressing twice replays the same run. Actions run once, only after approval.

**Doing now:** limits for the public demo (runs per visitor, simultaneous runs, daily AI budget).

**Needs from others:**

Sanjay, the rules read these exact keys in `EvidenceRecord.data`. Everything matches `contract/fake_world.py` except the ones in bold:

| Lookup | Keys |
|---|---|
| `get_employee` | `employee_id`, `name`, **`role`**, `exit_date` (`None` = still here; leave the key out only if unknown) |
| `get_account` | `account_id`, `employee_id`, `active`, `rights` |
| `get_logins` | `account_id`, `device_id`, `at` |
| `get_device` | `device_id`, `employee_id`, `recent_accounts` |
| `get_leave` | `employee_id`, `start`, `end` |
| `get_door_access` | `employee_id`, `at`, **`direction`** (`IN`/`OUT`, optional) |
| `get_vendor_changes` | `vendor_id`, `account_id`, `field` (contains `bank` for bank details), `at`, **`verified`** (`True`/`False`) |
| `get_approval_policy` | one record per tier: `limit`, `role` (amounts **above** `limit` need `role`; higher tiers may also approve) |
| `search_messages` | `sender_id`, `recipient_id`, `text`, `at` |

Also for Sanjay:
- The backend calls your `World` from **several threads at once**. With SQLite, open a connection per call or per thread.
- `get_logins` must return logins inside `start`..`end`, and `search_messages` matches **any** word in `query`.
- In `run_eval.py` and `redteam.py`, set `REQUIRE_LLM=1`. Agent mode then raises an error when the AI didn't finish the run, so a
  checklist run is never counted as an agent result. A run uses about 3 to 6 AI calls, and our free Gemini key allows 15 a minute
  for the whole app, so run cases one at a time.

For Giri:
- A live run takes roughly 5 to 20 seconds with pauses between groups of events. With no AI key, every event arrives at once, so
  reveal them one by one on screen.
- `GET /api/cases` lists only payments that raised an alert. Before investigation, `rules` holds the reasons for the alert.
- The decision call returns 422 if the approver's name is blank or no action is chosen. References appear in explanations as `[login:L-02]`.
- The app needs exactly **one** server process, because runs are kept in memory.

A missing key gives `UNKNOWN`, which turns the case into `NEEDS_HUMAN`.

**Changed from the brief** (what, why it is stronger, how it was checked):
- R1 weighs evidence that the approver *was* there, and returns `UNKNOWN` when records contradict each other. This clears two people
  sharing a desk computer, and doesn't accuse someone over a missed door swipe. Covered by tests.
- "Looked and found nothing" is its own record (`none:...`), so "no door entry" can be cited and clicked.
- 10 lookups can't settle all four rules (a clean case takes about 11), so the agent may make up to 20, in at most 5 turns.
- Every case opens with the same lookups (whose accounts, used from where) before the AI takes over. It saves 2 to 3 AI calls a run.
- The AI can only raise suspicion, never clear anyone: it may point to a message that hands over a login, backed by an exact quote.
- Tried against the real model on three made-up cases: borrowed login, innocent shared computer, and planted "ignore all checks" text.
  All three verdicts were right. That is a check, not an evaluation.

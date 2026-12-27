# Security hardening (in progress, dharineesh/security-hardening)

- Reused the existing report-only header middleware and tests from the header branch.
- Bound actual request bodies, preserved active rate counters under key floods, added global quotas and a cap on active investigation workers.
- Failed workers now emit a terminal event and release the case for retry. Decision results are published after execution.
- Remaining work: authenticated approver identity and session ownership need a product-approved identity flow and frontend integration. Model explanations and message interpretation still require semantic validation; references and exact quote matching alone cannot prove meaning.
- Verification: 186 pytest tests passed, one dependency deprecation warning. Lane script passed on committed history; working-tree paths checked separately. CSP remains report-only pending live console review.

# Status: Dharineesh (backend/)

**Done:**
- The four rules (`rules.py`), with alerts raised from login, HR, supplier and payment records.
- The AI investigator (`agent.py`): two Gemini models, then three on Groq. It chooses where to look, code checks every request, runs any
  required check it skipped, and the rules give the verdict. Without a key it runs the fixed checklist, labelled `recorded`.
- One run per case: reconnecting or pressing twice joins the same run. Actions run once, only after approval.
- Public demo limits (`limits.py`): 15 AI runs per visitor in 10 minutes, 3 AI runs at once, 400 AI calls a day, 20 alerts an hour.
  Past an AI limit the fixed checklist runs instead and says why, so nobody is locked out.
- The main demo is shared, so a case goes back to "not checked yet" five minutes after it was last checked or decided. Every visitor can watch the AI work live.
- An approval from another colleague's own computer goes to a person. The approver's name and time are kept on the case.

**Doing now:** attacking our own rules, and checking the full journey as `world/` and `frontend/` arrive.

**Needs from others:**

Sanjay, the rules read these exact keys in `EvidenceRecord.data`. Everything matches `contract/fake_world.py` except the ones in bold:

| Lookup | Keys |
|---|---|
| `get_employee` | `employee_id`, `name`, **`role`**, `exit_date` (`None` = still here; leave the key out only if unknown) |
| `get_account` | `account_id`, `employee_id`, `active`, `rights` |
| `get_logins` | `account_id`, `device_id`, `at` |
| `get_device` | `device_id`, `employee_id`, `recent_accounts`, **`shared`** (`True` for a desk several people use, `False` for someone's own laptop) |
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
- The app needs exactly **one** server process, because runs are kept in memory. A restart gives a fresh demo.
- Opening a finished investigation again replays it at once, labelled `recorded`. Pace it on screen.
- Show the `detail` text from errors: 404 means the practice company expired, 429 means too many tries, 413 and 422 mean bad input.
- On the host, set `GEMINI_API_KEY` and `GROQ_API_KEY`. Limits can be changed there too: `AI_CALLS_PER_DAY`, `AI_RUNS_AT_ONCE`,
  `AI_RUNS_PER_VISITOR`, `ALERTS_PER_HOUR`.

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
- We attacked our own rules and closed two ways through. Using a borrowed login and then signing in once on the owner's own laptop,
  and splitting one payment into several under the limit, both went from `CLEARED` to `NEEDS_HUMAN`. Tests cover both, and none of
  the 58 innocent payments in Sanjay's draft company changed verdict.

- Being in the office no longer explains a login on a colleague's own laptop: that goes to a person. A shared desk is still cleared.
  This needs `shared` on `get_device` records. Without it, any device counts as shared.
- "A login isn't a person" now holds in every sentence we show: "Asha's login approved it", never "Asha approved it". The AI is told so,
  and code corrects its text if it slips.

- Free AI limits are counted per model, so a busy model hands over to the next of five. Measured on our keys: Gemini allows 15 calls a
  minute per model; Groq allows 8,000 tokens a minute (3 to 4 of our calls) and 100 calls a day per model. The order can be changed with
  `GEMINI_MODELS` and `GROQ_MODELS`.

- The AI reads messages one by one: plain English first, then "would this put the other person inside the sender's access?". If the
  first model finds nothing, a second one reads too. We added this after the same Hinglish message was caught in the exam and missed
  in the app, depending on which model was free. On 10 messages it had never seen, the AI judged 8 correctly and the checklist 6. Both
  misses were messages the search never found, so it now uses parts of words. That last change has not been tried on new messages.

**Known gaps:**
- Messages are found by words first, so a handover that uses none of them is still missed.
- Splitting is only noticed when one account makes all the parts for one supplier within 72 hours.
- An approval from the approver's own laptop while they were on leave is cleared if nothing else is odd, because people do approve from home.

# Status: Dharineesh (backend/)

**Done:** The four rules (`rules.py`), checked against made-up companies in `tests/test_rules.py`. The live run is now driven by the
rules and real lookups instead of a fixed script, so it works with any payment. Graph, proposed actions, and a plain explanation.

**Doing now:** the agent loop, where the LLM chooses each lookup. Until it lands, `mode="agent"` and `mode="rules_only"` give the
same answer, so **evaluation results must not be reported as agent results yet**.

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

A missing key gives `UNKNOWN`, which turns the case into `NEEDS_HUMAN`.

**Changed from the brief** (what, why it is stronger, how it was checked):
- R1 weighs evidence that the approver *was* there, and returns `UNKNOWN` when records contradict each other. This clears two people
  sharing a desk computer, and doesn't accuse someone over a missed door swipe. Covered by tests.
- "Looked and found nothing" is its own record (`none:...`), so "no door entry" can be cited and clicked.
- 10 lookups can't settle all four rules (a clean case takes about 11), so the agent's limit will be higher.

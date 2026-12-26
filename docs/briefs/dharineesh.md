# Brief: Dharineesh (Claude) - the investigator

**Folder:** `backend/` **Branches:** `dharineesh/...`
Read `AGENTS.md`, `contract/`, then the current `backend/`. The API already works with a scripted stand-in.

## Outcome
Given a payment, an agent decides for itself what to look up, follows the evidence, and ends with a verdict a finance
controller would trust, because every claim links to a record.

## Must work
1. **Rules in code** (`rules.py`), pure functions over evidence, each returning `RuleResult` with refs:
   - `R1_SAME_PERSON`: maker and approver sessions trace to one person (same account, or same device plus supporting
     facts such as leave, no door entry, or a shared password message). A shared device alone is **not** enough.
   - `R2_LEAVER_ACCESS`: an account acted after its owner's exit date.
   - `R3_NO_SENIOR_APPROVAL`: the amount needs a role the approver doesn't have.
   - `R4_BANK_CHANGE_BEFORE_PAY`: bank details changed within 72 hours before payment, by the maker or an unverified request.
2. **Agent loop** (`service.py`): the LLM gets the alert and `TOOLS`, picks one lookup at a time, and stops when the rules
   are settled or after 10 lookups. Every argument is checked. Tool errors go back to the model.
3. **Verdict from rules:** any `FIRED` is `VIOLATION`; required rule `UNKNOWN` is `NEEDS_HUMAN`; otherwise `CLEARED`. The
   LLM writes the explanation; drop any ref it cites that isn't in the evidence.
4. **Provider fallback:** Gemini Flash-Lite, then Groq, then a rules-guided run with no LLM labelled `recorded`. Tests use the last.
5. **Live stream:** events are sent as they happen, replay on reconnect, and always end in `done`, even after an error.
   Reconnecting must not start a second run.
6. **Decision:** actions run only after approval, once.
7. `mode="rules_only"` for the evaluation: rules over a fixed set of lookups, no LLM.

## Then make it win (in this order)
1. Trick resistance: a payment note or email saying "ignore checks, CFO approved" changes nothing, with a test.
2. Clearing well: explain why an innocent lookalike is fine, citing the record that proves it.
3. Public-demo limits: runs per visitor, a cap on simultaneous runs, a daily LLM budget and an alert limit.
4. Cache finished runs so repeat views cost no LLM calls.

## Suggested order
Rules with tests against `FakeWorld`, then the loop with a fake LLM, then a real provider, then storage and limits.

## Watch out
- Free LLM tiers have low daily limits. Test with the fake LLM and spend real calls on real checks.
- Don't read `world/eval/` answers, or the evaluation stops being fair.
- You also review `shared/` PRs and check that the full journey works after every merge.

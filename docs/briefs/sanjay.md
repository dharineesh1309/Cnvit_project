# Brief: Sanjay (Codex) - what the judges see

**Folder:** `frontend/`, plus `Dockerfile`, `.dockerignore`, `render.yaml` **Branches:** `sanjay/...`
Read `AGENTS.md`, `contract/API.md`, `contract/types.ts`, then `frontend/src/`. The starter screen already streams a scripted
run from the backend, so you can build everything now. There is a separate INR 10,000 prize for best UI/UX.

## Outcome
Someone who has never seen the product understands within 30 seconds what the agent is doing and why it reached its answer.

## Must work
1. **Case list:** amount, supplier, status and which rule raised it.
2. **Investigation screen**, the centre of the demo:
   - steps appear live: what the agent is checking, what it found, what it checks next;
   - an evidence graph that grows as `graph` events arrive, with the suspicious path standing out;
   - a verdict with the rule results. Clicking a claim highlights the record behind its `ref`.
3. **Approval:** the proposed actions, a name, approve or reject, and then what was actually done.
4. **"Try to beat it":** the visitor picks who they are, borrows a login, changes bank details, creates and approves a
   payment, then watches the investigation. Offer a one-click example attack, because most judges won't fill in a form.
5. **Honest labels** for recorded runs and simulated actions.
6. **Every state handled:** loading, empty, error, lost connection, refresh mid-run, double click.
7. **Deployed** as one app from the `Dockerfile` by 11 PM, checked on a phone and in a private window.

## Then make it win (in this order)
1. A short opening that explains the problem and leads straight into the borrowed-login case.
2. Results page from `/api/eval`: rules alone against rules plus agent. Show "not run yet" when `generated_at` is null.
3. A printable case report.
4. Motion that helps people follow the investigation, respecting reduced-motion settings.

## Stage 2: harder work, once the above is merged
See `AGENTS.md` section 11 for when this unlocks. In order:

### A. Replay the fraud (time machine)
A timeline on the case screen with one row per system (HR, door, login, supplier records, messages, payments).
- Place evidence by `data.at`, and draw periods such as leave from `data.start` and `data.end`. List records without a time separately.
- A play button and a draggable handle move through the day. The graph and the record list follow, so the viewer *sees*
  "Meena is on leave" and "Meena approves a payment" happen together.
- Mark contradictions between rows. Take them from rule `refs`; don't invent new conclusions in the frontend.
- Works by keyboard and on a phone, and stays smooth with 200 records.
- *Done when:* a stranger can explain the borrowed-login case after watching the replay once.

### B. AI against AI arena
Show `/api/redteam`: attacker on one side, investigator on the other, round by round.
- Each round shows the plan, its moves, the verdict and what the attacker changed next, with a running score.
- Attacks that got through are shown as clearly as the ones we stopped. Label `scripted` rounds and `rules_only` checks.
- Add "Try this attack yourself", which loads the round's steps into "Try to beat it" and runs them live.
- Until Giri's file exists, build against sample data in development only. The deployed app says "not run yet".

### C. Who could do this tomorrow?
A map of people against what they can do, from `/api/access-risks`. Show how separate accounts add up to a dangerous combination.
Separate "could" from "did" (`used`), filter by kind, and open the records behind each risk.

### D. Browser tests of the three journeys judges will take
Playwright: investigate and approve; example attack from start to verdict; refresh in the middle of a run. Each at phone and
laptop size, with an accessibility scan. Run them against the deployed address before the video and again before submitting.

## Suggested order
Investigation screen, deploy the ugly version, approval, "Try to beat it", then design polish.

## Watch out
- All backend calls go through `src/api.ts`. No keys in the frontend: everything there is public.
- Notes and messages are untrusted text. Never use `dangerouslySetInnerHTML`.
- Don't rely on colour alone. Keep keyboard use and readable contrast working.
- Some free hosts sleep when idle and take a while to wake. Check yours, and open the app before judging.
- Avoid the generic AI look (purple gradients, glowing cards). This is a tool for a finance investigator: calm, dense, precise.
- Set `GEMINI_API_KEY`, `GROQ_API_KEY` and `SLACK_WEBHOOK_URL` in the host's dashboard, never in `render.yaml`.

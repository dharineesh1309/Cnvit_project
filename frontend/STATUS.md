# Status: Giri (frontend/)

**Obsidian gold redesign (in progress, Sanjay explicitly authorized frontend work):** `giri/obsidian-gold` adds a black and brushed-gold palette, warm metallic background keys, page entrance transitions, and a 4.8-second opening with two falling, rotating gold keys, light trails, particles and water-like rings. It plays once per tab, can be replayed from the footer, and supports Skip, Escape and reduced-motion preferences. The opening isolates keyboard focus; navigation returns focus to the new page. Visually checked at phone width and 1440px, with real local API data, replay, skip and navigation. No new dependencies. User approval is required before opening a PR.

**Done:** (first version written by Dharineesh on `hotfix/first-screen` so we could deploy tonight; Giri owns it from here)

- Case list, live investigation, verdict with the record behind every claim, approve or decline, evidence map.
- "Two logins, how many people?" panel: both logins side by side, with the shared computer marked.
- "Try to beat it": five ready-made attacks, or plan your own.
- "Results" page: reads the real exam report and says "not run yet" when there isn't one.
- `render.yaml`, and a `Dockerfile` start command that stops cleanly.

How it was checked: a scripted browser at 1366x768 and 390x844 went through a full case, an approval, a ready-made attack, a hand-made plan, a refresh
in the middle of a run and a missing case, with an accessibility scan of every screen.

**Doing now:** In progress on giri/investigation-workspace: printable case reports, stream recovery and reduced-motion-aware step transitions. The production build and 157 pytest tests passed. The PR check passed. One dependency deprecation warning remains.

**Needs from others:** Approval to open the gold redesign PR. Validation: production build passed and 177 Python tests passed (one existing Starlette deprecation warning).

**Not checked yet:** a real Slack webhook.

**Changed from the brief** (what, why it is stronger, how it was checked): colours have one meaning each. Amber is a person,
blue is a login or a computer, so "two logins, one person" can be seen without reading. Please keep them that way.

**Printable reports:** In progress. Added a print view using the case data already returned by the API. Print styling removes navigation and controls and retains evidence and simulated-action labels. Verified with the production build. Browser print preview still needs a visual check.

**Recovery and motion:** In progress. A stalled reconnect now surfaces the existing retry control after 15 seconds. New investigation steps animate only when reduced motion is not requested. Build, pytest and check_pr passed. Browser tooling timed out during this session, so visual verification remains pending. Deployment and Stage 2 remain pending human approval and the section 11 prerequisites.

**Browser check (Dharineesh, 27 Dec):** case reports, step animation and every screen passed at laptop and phone size, and the printed report was read page by page. The stall timer restarted on every failed retry, so it never ended while the server was down. It now starts once; checked by stopping the server in the middle of a run.

**Review fixes (Dharineesh, `hotfix/review-gaps`, 27 Dec):** a message has a "Send it to" choice, a fifth ready-made attack hands over an open laptop, practice cases say what really happened after the verdict, the record and the printed report show who decided and when, and a mangled case link no longer shows a blank page.

**Glass redesign (Dharineesh, `hotfix/glass-ui`, 27 Dec):** new look on every screen, same words, links, forms and logic. `Glass.tsx` draws two glass keys in one WebGL shader, with no new library. Screens call `pose()`: apart means two people, fused and red means one person broke the rule, one gold ring with two shafts means nobody can tell yet. Colours still mean the same: amber is a person, blue is a login or computer. It draws only while something moves, lowers its own detail on slow graphics, and falls back to a plain background without WebGL. Checked in a browser from 320 to 1920 px, with reduced motion, without WebGL, printed, and with an accessibility scan of every screen.

**Weak spots (Dharineesh, `hotfix/weak-spots`, 27 Dec):** `WeakSpots.tsx` shows Sanjay's `/api/access-risks` under the flagged payments, in three groups, with the records behind each name. A person can approve the suggested fix: the scan runs again with it in place, stores nothing, and the spot opens again after five minutes. Checked in a browser from 320 to 1920 px with an accessibility scan.

**About (Dharineesh, `hotfix/about`, 27 Dec):** `About.tsx` explains how it works: case P-01 drawn as a diagram, the four steps, the rules, the AI's limits and what we can still miss. If a rule or P-01 changes, change this page too. On a phone the "Try to beat it" tab reads "Try it", so four tabs fit at 320 px.

**Sharp keys (Dharineesh, `hotfix/sharp-keys`, 27 Dec):** the keys are always drawn at the screen's own resolution. A slow device gets fewer samples per pixel, then a still picture, never a soft one. Checked at 1x, 1.5x, 2x and 3x screens, with reduced motion, after printing and without a graphics chip.

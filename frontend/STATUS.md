# Status: Giri (frontend/)

**Done:** (first version written by Dharineesh on `hotfix/first-screen` so we could deploy tonight; Giri owns it from here)

- Case list, live investigation, verdict with the record behind every claim, approve or decline, evidence map.
- "Two logins, how many people?" panel: both logins side by side, with the shared computer marked.
- "Try to beat it": four ready-made attacks, or plan your own.
- "Results" page: reads the real exam report and says "not run yet" when there isn't one.
- `render.yaml`, and a `Dockerfile` start command that stops cleanly.

How it was checked: a scripted browser at 1366x768 and 390x844 went through a full case, an approval, a ready-made attack, a hand-made plan, a refresh
in the middle of a run and a missing case, with an accessibility scan of every screen.

**Doing now:** In progress on giri/investigation-workspace: printable case reports. The report includes payment details, rule citations, evidence and action results. Production frontend build passed. Full pytest passed (157 tests), with one dependency deprecation warning.

**Needs from others:** -

**Not checked yet:** a real Slack webhook.

**Changed from the brief** (what, why it is stronger, how it was checked): colours have one meaning each. Amber is a person,
blue is a login or a computer, so "two logins, one person" can be seen without reading. Please keep them that way.

**Printable reports:** In progress. Added a print view using the case data already returned by the API. Print styling removes navigation and controls and retains evidence and simulated-action labels. Verified with the production build. Browser print preview still needs a visual check.

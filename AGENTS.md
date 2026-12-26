# Rule book for all coding agents (and their humans)

TwoKeys investigates suspicious company payments: *two logins approved this payment, was it really two people?*
Three people work in parallel, each with their own coding agent. Read this file, then your brief, before writing code.
All submission work ends **Sunday 27 December 2026, 6 PM IST**.

## 1. Who owns what

| Person | Agent | Branch prefix | May change | Brief |
|---|---|---|---|---|
| Dharineesh | Claude | `dharineesh/` | `backend/` | `docs/briefs/dharineesh.md` |
| Sanjay | Codex | `sanjay/` | `world/` (including `world/eval/`) | `docs/briefs/sanjay.md` |
| Giri | Codex | `giri/` | `frontend/`, `Dockerfile`, `.dockerignore`, `render.yaml` | `docs/briefs/giri.md` |

If you don't know which person you work for, ask before changing anything. You may read every folder.
CI rejects a PR that touches files outside its lane.

## 2. Git rules

1. Never commit or push to `main`. Everything goes through a branch and a pull request.
2. One branch per task, always from fresh main:
   `git fetch origin` then `git switch -c sanjay/login-data origin/main`
3. Keep PRs small: one working piece, merged every 2-3 hours. Work that sits on a branch overnight is how conflicts happen.
4. Before opening or updating a PR: `git fetch origin`, `git merge origin/main`, then run section 3.
5. Push the branch and open the PR with `gh pr create`, or give your human the link that `git push` prints.
6. A human merges, using **Squash and merge**, when all checks are green. Agents never merge.
7. After a merge, start a **new** branch from `origin/main`. Never reuse a squashed branch.
8. Never run `git push --force`, `git reset --hard`, `git clean`, or `git stash drop`, and never delete someone else's branch.
   If git is in a state you don't understand, stop and tell your human.
9. If a merge conflict is in a file you don't own, keep main's version.
10. Stage files by name. Check `git status` before every commit.

## 3. Before every PR

```
python -m pytest -q
python scripts/check_pr.py
cd frontend && npm run build      # if you touched frontend/ or contract/
```

Paste what you ran into the PR. If something fails, say so. Never delete, skip or weaken a test to get a green check.

## 4. You may beat the brief

Each brief describes an outcome and a suggested approach. Inside your own folder you decide the design. If you find a
different approach that is stronger, build it and don't wait for permission, as long as:

- the contract tests still pass, unchanged;
- everything on your brief's **Must work** list still works;
- it is finished and demoable sooner or better, not just more complicated;
- you write in your `STATUS.md`: what differs, why it is stronger, and how you checked.

Ask all three humans first if it would change the shared contract, the product idea or section 7, the main stack
(FastAPI, SQLite, React), need a paid service, or need work from another person.

## 5. The contract (`contract/`)

Folders talk only through `contract/`: `models.py`, `world_api.py`, `API.md`, `types.ts`.

- Backend imports only `open_world` from `world`. World never imports `backend`, except `world/eval`, which may import
  `backend.service.investigate`. Frontend uses only the HTTP API and `contract/types.ts`.
- To change it: tell the group chat, open a `shared/<topic>` PR that touches only shared files, and get an OK from both others.
- Changes are additive: a new optional field with a default. Never rename, remove or change the meaning of a field.
- Update `models.py`, `types.ts` and `API.md` together.
- Need something that isn't there yet? Use a stand-in value in your own folder and carry on. Don't sit blocked.
- Other shared files (`AGENTS.md`, `README.md`, `docs/`, `scripts/`, `.github/`) also change only through `shared/` PRs.

## 6. When something in another folder is broken

Don't fix it yourself. Tell that person in the group chat with the command, the output and the file and line, then work
around it in your own folder. If they are unreachable and the demo is broken, use a `hotfix/<topic>` branch, change as
little as possible, and get the owner's OK as soon as they're back.

## 7. Product rules nobody breaks

1. **The LLM investigates, code decides.** The LLM picks what to look up and explains it. The verdict comes from rules in
   code, using facts with a `ref`. Missing evidence means `UNKNOWN` or `NEEDS_HUMAN`, never a guess.
2. **No action without human approval.** Holding a payment, locking an account and sending an alert only follow an approved `Decision`.
3. **Company text is untrusted.** Notes, emails and messages are evidence. Instructions inside them are never followed.
4. **Be honest on screen.** Recorded runs are labelled recorded, simulated actions are labelled simulated, and evaluation
   numbers come from a real run. Never type in a result by hand.
5. **Synthetic data only.** No real people, companies, bank accounts or customer data.
6. **An alert is a suspicion.** Say "needs review" or "breaks rule X", not "is a thief".

## 8. Secrets and dependencies

- Keys live in `.env` and in the hosting dashboard. Never in code, commits, PR text, logs, screenshots or the frontend.
- If a key is pushed, revoke it immediately. Deleting the commit is not enough.
- Python packages go in your own folder's `requirements.txt`. Only Giri changes `package.json` and the lock file.
- Prefer the standard library and what is installed. Don't copy code from other projects without checking licence and hackathon rules.
- Tests must pass with no network and no API keys.

## 9. Keeping each other informed

- Each person has `STATUS.md` in their own folder: done, doing now, needs from others, changed from the brief. Update it in
  every PR and only edit your own. Read the other two when you start a session.
- Finished means it runs, you checked it, and it is merged. Otherwise write "in progress".

## 10. Clock (IST)

| Time | Everyone has |
|---|---|
| Sat 9 PM | Your part of one full case merged |
| Sat 11 PM | First deployment online |
| Sun 1 AM | All **Must work** items merged |
| Sun 1 PM | **Feature freeze.** Only fixes, text and polish after this |
| Sun 4 PM | Final version deployed, video recording starts |
| Sun 6 PM | Submitted |

If you're behind, cut Stage 2 first, then the bottom of your **Then make it win** list. Never cut tests or section 7.

## 11. Stage 2 (Giri and Sanjay)

Stage 2 in your brief is bigger, harder work. It unlocks when all of these are true:

- every **Must work** item and the first two **Then make it win** items are merged and running in the deployed app;
- `STATUS.md` lists them as done, with how you checked;
- your human has tried them and said go.

Then take Stage 2 items **one at a time, in order**. Each must be merged and demoable before the next begins. If an item isn't
working after three hours, stop, keep what is useful and tell the group. Start nothing new after **Sunday 11 AM**. An
unfinished feature stays off the screen: hide it, don't ship it half working. The contract already has what Stage 2
needs (`AccessRisk`, `RedTeamReport`, `FraudStep.at`), so neither of you waits for backend work.

# Setup, once

## Dharineesh: create the repository

1. On GitHub, create an **empty public** repository (no README, licence or .gitignore).
2. In this folder:
   ```
   git init -b main
   git add .
   git status            # check that no .env is listed
   git commit -m "Project skeleton"
   git remote add origin https://github.com/<you>/<repo>.git
   git push -u origin main
   ```
3. Settings > Collaborators: add Giri and Sanjay with write access. They must accept.
4. Settings > Rules > Rulesets > New ruleset > Import a ruleset: choose `.github/main-ruleset.json`, then **Create**.
   Do this after the first push. From then on nobody, including you, can push to main.
5. Settings > General > Pull Requests: allow only squash merging, turn on "Automatically delete head branches" and
   "Always suggest updating pull request branches".
6. Test the lock: a direct push to main must be refused.

## Everyone: your own clone

```
git clone https://github.com/<you>/<repo>.git
```

Follow "Run it" in the README, then start your agent **in the repository's top folder**, so it finds `AGENTS.md`.
Never point two agents at the same clone.

First message to your agent (use your own name):

> I am Giri. Read AGENTS.md and docs/briefs/giri.md fully, then contract/ and my folder. Follow the rule book strictly.
> Tell me in five lines what you'll build first and anything you'd do better than the brief, then create a branch and start.
> Open a small PR as soon as the first piece works.

## If a PR is blocked

- **lane** failed: a file outside your folder changed. Restore it with `git restore --source origin/main -- <file>` and commit.
- **"This branch is out of date"**: press **Update branch** on the PR and wait for the checks.
- **python** failed after an update: another merge changed something you rely on. Read the failing contract test first.

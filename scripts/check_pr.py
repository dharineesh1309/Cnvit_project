"""Runs on every PR: did this branch stay in its lane, and is it free of secrets?

    python scripts/check_pr.py                 # checks your current branch against origin/main
    python scripts/check_pr.py <branch> <base> # what CI does
"""
from __future__ import annotations

import re
import subprocess
import sys

SHARED = ("contract/", "docs/", "scripts/", ".github/", "AGENTS.md", "CLAUDE.md", "README.md",
          ".gitignore", ".gitattributes", ".env.example", "pytest.ini")
LANES = {
    "dharineesh": ("backend/",),
    "giri": ("world/",),
    "sanjay": ("frontend/", "Dockerfile", ".dockerignore", "render.yaml"),
    "shared": SHARED,
}
# hotfix/ may touch anything: only with the folder owner's OK (AGENTS.md section 6).
SECRETS = re.compile(r"gsk_[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_-]{30,}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}"
                     r"|github_pat_[A-Za-z0-9_]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}"
                     r"|hooks\.slack\.com/services/T\w+/B\w+/\w+|-----BEGIN [A-Z ]*PRIVATE KEY")
BANNED = re.compile(r"(^|/)(\.env(\.(?!example$)[^/]*)?|node_modules/.*|__pycache__/.*|\.venv/.*|dist/.*|[^/]+\.(sqlite|db))$")


def lane_errors(branch: str, files: list[str]) -> list[str]:
    lane, _, topic = branch.partition("/")
    if lane == "hotfix" and topic:
        return []
    if lane not in LANES or not topic:
        return [f"branch '{branch}' must be named <lane>/<topic>; lanes: {', '.join(LANES)}, hotfix"]
    # str.startswith is right for folders; exact match for single files
    ok = lambda f: any(f.startswith(p) if p.endswith("/") else f == p for p in LANES[lane])  # noqa: E731
    return [f"{f} is outside the '{lane}' lane" for f in files if not ok(f)]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


def main(argv: list[str]) -> int:
    branch = argv[0] if argv else git("branch", "--show-current").strip()
    base = argv[1] if len(argv) > 1 else "origin/main"
    files = [f for f in git("diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD").split("\0") if f]
    alive = [f for f in git("diff", "--name-only", "--no-renames", "--diff-filter=d", "-z", f"{base}...HEAD").split("\0") if f]
    errors = lane_errors(branch, files)
    errors += [f"{f} must not be committed" for f in alive if BANNED.search(f)]
    # every commit, not just the final diff: a secret added then removed is still public
    log = git("log", "-p", "--no-color", "--format=commit %h", f"{base}..HEAD")
    if any(SECRETS.search(line) for line in log.splitlines() if line.startswith("+")):
        errors.append("a secret is in this branch's commits: revoke that key now, then ask before rewriting anything")
    for e in errors:
        print("FAIL", e)
    print(f"{len(files)} file(s) checked on {branch}: {'FAILED' if errors else 'ok'}")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

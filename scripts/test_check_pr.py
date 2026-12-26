from check_pr import BANNED, SECRETS, lane_errors


def test_lanes():
    assert not lane_errors("sanjay/seed", ["world/seed.py", "world/eval/cases.json"])
    assert lane_errors("sanjay/seed", ["backend/app.py"])
    assert lane_errors("sanjay/seed", ["contract/models.py"])
    assert not lane_errors("giri/deploy", ["Dockerfile", "frontend/src/App.tsx"])
    assert lane_errors("giri/deploy", ["Dockerfile.old"])
    assert not lane_errors("shared/field", ["contract/models.py", "AGENTS.md"])
    assert lane_errors("shared/field", ["backend/app.py"])
    assert not lane_errors("hotfix/demo", ["backend/app.py", "frontend/src/App.tsx"])
    assert lane_errors("my-branch", ["world/a.py"]) and lane_errors("sanjay/", []) and lane_errors("main", [])


def test_files_and_secrets():
    assert all(BANNED.search(f) for f in (".env", "world/.env", ".env.local", "frontend/node_modules/a/b.js", "world/x.sqlite"))
    assert not any(BANNED.search(f) for f in (".env.example", "world/seed.py", "frontend/src/env.ts"))
    assert SECRETS.search("KEY=gsk_" + "a" * 40) and SECRETS.search("AIza" + "b" * 35)
    assert not SECRETS.search("GROQ_API_KEY=") and not SECRETS.search("https://hooks.slack.com/services/...")

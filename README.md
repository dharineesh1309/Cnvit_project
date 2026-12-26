# TwoKeys

*Two logins approved this payment. Was it really two people?*

An AI agent that investigates suspicious company payments across HR, login, door, payment and message records, shows its
evidence, and acts only after a person approves. All data is synthetic.

**Status:** skeleton. The investigation is a scripted stand-in until the real parts are merged.

## Run it

Needs Python 3.10+ and Node 22.12+.

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt -r world/requirements.txt -r contract/requirements-dev.txt
copy .env.example .env            # macOS/Linux: cp
uvicorn backend.app:app --reload --env-file .env
```

In a second terminal:

```
cd frontend
npm ci
npm run dev                       # open the address it prints
```

As one app, the way it is deployed: `docker build -t twokeys .` then `docker run --rm -p 8000:8000 --env-file .env twokeys`

## Where things are

| Folder | What | Owner |
|---|---|---|
| `backend/` | Agent, rules, HTTP API | Dharineesh |
| `world/` | Simulated company systems, evaluation | Giri |
| `frontend/` | Screens | Sanjay |
| `contract/` | Shared data format and integration tests | everyone, through `shared/` PRs |

Contributors and coding agents: start with [AGENTS.md](AGENTS.md).

# TwoKeys

**Two logins approved this payment. Was it really two people?**

Companies ask for two people on every large payment. The computer only sees two logins. If one person uses a colleague's
login, the payment looks properly approved.

TwoKeys is an AI agent that checks. It looks through HR, login, office door, payment, supplier and message records, shows
the record behind every claim, and does nothing until a person approves.

**Try it: https://twokeys-wkvi.onrender.com** (free hosting, so the first visit after a quiet spell can take about a minute)

![A live investigation: the agent's steps on the left, and both logins traced to the same computer on the right](docs/screenshot.png)

## Two minutes with it

1. Open **See the borrowed login case** and press **Investigate**. Watch the agent choose what to check next.
2. Read the verdict. Click any blue reference to see the record it came from.
3. Approve or decline what it suggests. Nothing happens before that.
4. Go to **Try to beat it**, get your own copy of the company, and try to get a bad payment through.

Every person, company and payment is made up. Holding a payment and locking a login are simulated, and the screen says so.

## How it works

1. **Rules in code flag a payment** worth a closer look.
2. **The AI investigates.** It picks from nine read-only lookups and reads the results before deciding what to look at next.
   Code checks every request it makes, and runs any required check it skipped.
3. **Code decides.** Four company rules, each citing the records it used, give the verdict.
4. **A person approves** any action.

| Rule | Broken when |
|---|---|
| Two different people | the records show one person behind both logins |
| No leavers' logins | a login was used after its owner left |
| Senior approval | a large payment was approved by someone too junior, or by nobody |
| Safe bank details | a supplier's bank account changed in the 72 hours before payment, and nobody verified it or one of the two logins on the payment made the change |

Any broken rule means **violation**. If something needed is missing or contradictory, the answer is **a person needs to look
at this**, never a guess. Otherwise the payment is cleared.

Why the AI doesn't get the final say:

- It can raise suspicion, but it can't clear anyone.
- Company messages are treated as evidence. Instructions written inside them are not followed.
- When it says a message hands over a login, it must quote the exact words, and code checks the quote.

If every AI model is busy or no key is set, a fixed checklist runs instead and the screen says so.

## Results

We ran 20 payments with known answers: 9 violations, 8 innocent ones and 3 with missing records.

| | Right |
|---|---|
| AI agent, choosing its own checks | 20 of 20 |
| Fixed checklist, no AI | 20 of 20 |

Run live on 26 December 2026. The full table is on the site under **Results**.

The scores are equal because the same rules in code decide both. This exam shows that letting the AI choose its own path
costs no accuracy. It doesn't show that the AI is more accurate than a checklist. We also wrote the cases ourselves, so this
is not a measure of real-world performance.

## What it can still miss

- A payment split into smaller ones is only noticed when one login makes them all, to one supplier, within 72 hours.
- Approving from your own laptop while on leave is allowed if nothing else looks odd, because people do work from home.

## Run it yourself

With Docker:

```
docker build -t twokeys .
docker run --rm -p 8000:8000 --env-file .env twokeys
```

Then open http://localhost:8000. First copy `.env.example` to `.env`. It works with every value empty, on the fixed checklist.
For live AI, add a free [Gemini](https://aistudio.google.com/apikey) or [Groq](https://console.groq.com/keys) key.

For development you need Python 3.10+ and Node 22.12+:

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

Tests: `python -m pytest`. They need no key and no network. To rerun the exam, set a key in your environment and use
`python -m world.eval.run_eval`.

To deploy on Render, choose **New > Blueprint** and pick this repository. [render.yaml](render.yaml) does the rest.

## Where things are

Built with FastAPI, SQLite, React and TypeScript, shipped as one container.

| Folder | What | Owner |
|---|---|---|
| `backend/` | Agent, rules, HTTP API | Dharineesh |
| `world/` | Simulated company systems, exam | Sanjay |
| `frontend/` | Screens | Giri |
| `contract/` | Shared data format and integration tests | everyone, through `shared/` PRs |

Contributors and coding agents: start with [AGENTS.md](AGENTS.md).

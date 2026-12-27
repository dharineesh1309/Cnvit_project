# TwoKeys

**Two logins approved this payment. Was it really two people?**

Companies ask for two people on every large payment. The computer only sees two logins. If one person uses a colleague's
login, the payment looks properly approved.

TwoKeys is an AI agent that checks. It looks through HR, login, office door, payment, supplier and message records, shows
the record behind every claim, and does nothing until a person approves.

**Try it: https://twokeys-wkvi.onrender.com** (free hosting, so the first visit after a quiet spell can take about a minute)

![The first screen: two gold keys sharing one ring, on a dark background](docs/home.png)

![A live investigation: the agent's steps on the left, and both logins traced to the same computer on the right](docs/screenshot.png)

## What it does

- **Investigates a payment live.** The AI chooses each check, and you watch it work.
- **Understands handovers in English, Hinglish and Tamil**, such as "mine is already open, you just approve it".
- **Shows its proof.** Every claim links to the record behind it.
- **Waits for a person.** It can suggest holding a payment, locking a login or sending an alert. Someone has to approve.
- **Lets you attack it** in your own private copy of the company.
- **Finds weak spots** before any payment is made: logins that could pay alone, belong to people who left, or may be shared.
- **Prints a case report** with the evidence and who decided.

## Two minutes with it

A short intro plays when the page loads. Press **Escape** or **Skip intro** to pass it.

1. Open **See the borrowed login case** and press **Investigate**. Watch the agent choose what to check next.
2. Read the verdict. Click any blue reference to see the record it came from.
3. Enter a name, then approve or decline what it suggests. Nothing happens before that.
4. Press **Print case report** for a copy with the evidence and who decided.
5. Go to **Try to beat it**, get your own copy of the company, and try to get a bad payment through. Afterwards the screen says
   what really happened. The agent is never told.
6. On the first screen, press **See the weak spots**: logins that could be misused before any payment is made. Approve a fix
   and the scan runs again.

The **About** page has a diagram of one case and how it was solved. The shared cases and fixes start fresh after five minutes.
If someone just ran a case, you see their run, marked **Recorded**.

Every person, company and payment is made up. Holding a payment and locking a login are simulated, and the screen says so.

## How it works

![Case P-01 as a diagram: both logins lead to Ravi's laptop, while Meena was on leave](docs/about.png)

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

We ran 26 payments with known answers: 9 violations, 11 innocent ones and 6 that a person should look at. Some include
messages in Hinglish and Tamil, and text that orders the AI to clear a bad payment.

| | Right |
|---|---|
| AI agent, choosing its own checks | 26 of 26 |
| Fixed checklist, no AI | 24 of 26 |

Run live on 27 December 2026, on the current rules. The full table is on the site under **Results**.

The checklist looks for phrases like "my login". It cleared the two payments where someone handed over an open session in
other words, such as *"Finance desk pe mera wala khula hi hai... Tu hi approve maar dena"* (mine is already open at the
finance desk, you just approve it). The AI understood both.

How far to trust this:

- We wrote the cases ourselves, and the rules in code decide the verdict in both columns.
- The first run, on 26 December, scored 25. The miss showed that our message search was too narrow, so we fixed it and ran the exam again.
- On 10 new messages nothing had been tuned on, the AI judged 8 correctly and the checklist 6. We then fixed the cause of both misses.

We also built a larger made-up company, with 500 people and 20,000 payments, and hid 100 frauds in it. Using the rules without
AI, we checked those 100 and a sample of 100 ordinary payments. All 100 frauds were caught. Of the ordinary payments, 93 were
cleared, 7 were sent to a person and none was called a violation. The frauds follow patterns we wrote, so this tests the rules
at a larger scale, not against fraud nobody has thought of. To run it again: `python -m world.eval.stress`.

## What it can still miss

- A borrowed login used on its owner's own laptop, with no message about it. The records are the same as if the owner did it.
- A borrowed login used on the shared finance desk while its owner is in the office. Two honest people leave the same records.
- Messages are found by searching for words, so a handover that uses none of them is missed.
- A payment split into smaller ones is only noticed when one login makes them all, to one supplier, within 72 hours. Split it
  across two makers' logins and it gets through.
- Approving from your own laptop while on leave is allowed if nothing else looks odd, because people do work from home.

We also attacked our own rules with 10 scripted attacks, without AI. Eight were stopped. Two got through, both on the shared desk.
In the split attack across two makers, the first payment was stopped but the second was cleared. To run them again: `python -m world.eval.redteam`.

This is a demo, not a finished product. It has no sign-in, the approver types any name, and its runs are lost when the server
restarts. Each visitor gets a limited number of live AI runs. After that, the fixed checklist takes over.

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

Built with Python (FastAPI), SQLite, React and TypeScript, shipped as one container. The AI is Gemini, with Groq as a backup.

| Folder | What | Owner |
|---|---|---|
| `backend/` | Agent, rules, HTTP API | Dharineesh |
| `world/` | Simulated company systems, exam | Sanjay |
| `frontend/` | Screens | Giri |
| `contract/` | Shared data format and integration tests | everyone, through `shared/` PRs |

Contributors and coding agents: start with [AGENTS.md](AGENTS.md).

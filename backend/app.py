"""HTTP API. Owner: Dharineesh. Contract: contract/API.md. Run: uvicorn backend.app:app --reload"""
from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.types import ASGIApp, Receive, Scope, Send
from fastapi.staticfiles import StaticFiles

from backend import service
from backend.facts import IST
from backend.limits import Limits
from backend.runs import RunCapacityError, Runs
from backend.security_headers import SecuredFastAPI
from contract.models import (AccessRisk, ActionResult, Case, Decision, EvalReport, FraudStep, RedTeamReport,
                             RunStarted, SandboxOptions, StepResult, SubmitResult)
from world import open_world

ROOT = Path(__file__).resolve().parent.parent
app = SecuredFastAPI(title="TwoKeys")
cases: dict[str, Case] = {}                       # in memory, like runs: a restart gives a fresh demo
runs = Runs()
checked: set[str] = set()                         # payments already looked at for alerts
lock = threading.RLock()
limits = Limits()
sandboxes: dict[str, None] = {}                   # ids we handed out, oldest first
MAX_SANDBOXES = 200
RESET_AFTER = 300                                 # seconds until a finished demo case is new again
opened: dict[str, Case] = {}                      # main cases as they were before anyone investigated them
finished: dict[str, float] = {}                   # main case -> when it was last investigated or decided
deciding: set[str] = set()                       # decisions currently executing
fixes: dict[str, tuple[str, float]] = {}          # weak spot -> who approved closing it, and when


class RequestSizeLimit:
    """Bound the actual body before FastAPI parses it, including chunked requests."""
    def __init__(self, app: ASGIApp, max_bytes: int = 20_000):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        lengths = [v for k, v in scope["headers"] if k.lower() == b"content-length"]
        if lengths:
            if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 20:
                return await JSONResponse({"detail": "Invalid content length"}, 400)(scope, receive, send)
            if int(lengths[0]) > self.max_bytes:
                return await JSONResponse({"detail": "Request too large"}, 413)(scope, receive, send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_bytes:
                return await JSONResponse({"detail": "Request too large"}, 413)(scope, receive, send)
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        body = b"".join(chunks)
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


app.add_middleware(RequestSizeLimit)


def visitor(request: Request) -> str:
    """Who is asking, for fair sharing only. The header can be faked, so the daily and simultaneous caps don't rely on it."""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return (forwarded or (request.client.host if request.client else "unknown"))[:64]


def fair(what: str):
    def check(who: str = Depends(visitor)) -> str:
        if not limits.allow(what, who):
            raise HTTPException(429, "That's a lot in a short time. Please try again in a few minutes.")
        return who
    return check


def load_main_cases() -> None:
    with lock:
        for p in open_world().list_payments():
            if p.payment_id not in checked:
                case = service.triage(p.payment_id)
                checked.add(p.payment_id)
                if case:
                    cases[case.case_id] = opened[case.case_id] = case


def save(case: Case) -> None:
    with lock:
        cases[case.case_id] = case


def finish(case: Case) -> None:
    with lock:
        save(case)
        if case.sandbox_id is None:
            finished[case.case_id] = time.monotonic()


def reset_finished() -> None:
    """The main demo is shared: the next visitor should also see the AI work live, and get to decide."""
    with lock:
        for cid, when in list(finished.items()):
            if time.monotonic() - when >= RESET_AFTER:
                del finished[cid]
                cases[cid] = opened[cid]
                runs.forget([cid])


def find(case_id: str) -> Case:
    load_main_cases()
    reset_finished()
    if case_id not in cases:
        raise HTTPException(404, "no such case")
    return cases[case_id]


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/cases", response_model=list[Case])
def list_cases():
    load_main_cases()
    reset_finished()
    return [c for c in cases.values() if c.sandbox_id is None]


@app.get("/api/cases/{case_id}", response_model=Case)
def get_case(case_id: str):
    return find(case_id)


@app.post("/api/cases/{case_id}/investigate", response_model=RunStarted)
def start(case_id: str, who: str = Depends(fair("run"))):
    with lock:
        case = find(case_id)
        if case_id in deciding:
            raise HTTPException(409, "A decision is already being processed")

        def failed():
            with lock:
                save(case.model_copy(update={"status": "OPEN"}))
                runs.forget([case_id])
        try:
            run = runs.start(case_id, lambda: limits.investigate(case.payment.payment_id, case.sandbox_id, who), finish,
                             again=lambda: case.status in ("AWAITING_APPROVAL", "CLEARED") and limits.ai_ready(),
                             on_failed=failed)
        except RunCapacityError:
            raise HTTPException(429, "Investigations are busy. Please try again shortly.")
        if case_id in finished and not run.over:      # checked again, this time with AI: the clock starts over
            finished[case_id] = time.monotonic()
        if case.status == "OPEN":
            save(case.model_copy(update={"status": "INVESTIGATING"}))
    return RunStarted(run_id=run.run_id)


@app.get("/api/runs/{run_id}/events")
async def events(run_id: str):
    run = runs.by_id.get(run_id)
    if run is None:
        raise HTTPException(404, "no such run")

    async def lines():
        async for e in run.stream():
            yield f"data: {e.model_dump_json()}\n\n" if e else ": still working\n\n"
    return StreamingResponse(lines(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/cases/{case_id}/decision", response_model=Case)
def decide(case_id: str, d: Decision):
    with lock:                                    # whoever changes the status first wins, so actions run once
        case = find(case_id)
        if case_id in deciding:
            raise HTTPException(409, "A decision is already being processed")
        if case.status != "AWAITING_APPROVAL":
            raise HTTPException(409, f"case is {case.status}")
        if not d.approver.strip() or len(d.approver) > 100:
            raise HTTPException(422, "enter the approver's name")
        if d.decision == "APPROVE" and (not d.action_ids or set(d.action_ids) - {a.action_id for a in case.actions}):
            raise HTTPException(422, "choose at least one of the proposed actions")
        case = case.model_copy(deep=True, update={
            "status": "ACTIONED" if d.decision == "APPROVE" else "REJECTED",
            "decided_by": " ".join(d.approver.split()), "decided_at": datetime.now(IST).isoformat(timespec="seconds")})
        deciding.add(case_id)
    if d.decision == "APPROVE":
        for a in case.actions:
            if a.action_id in d.action_ids:
                if a.kind == "SEND_ALERT" and not limits.allow_alert():
                    a.result = ActionResult(ok=False, kind=a.kind, target=a.target, detail="Not sent: the demo's hourly alert limit is reached.")
                    continue
                try:
                    a.result = open_world(case.sandbox_id).apply_action(a.kind, a.target, a.reason)
                except Exception as e:
                    a.result = ActionResult(ok=False, kind=a.kind, target=a.target, detail=f"Failed ({type(e).__name__}). Nothing was confirmed.")
    with lock:
        finish(case)
        deciding.discard(case_id)
    return case


@app.post("/api/sandbox", response_model=SandboxOptions)
def new_sandbox(_: str = Depends(fair("sandbox"))):
    sid = "sb" + uuid.uuid4().hex[:10]
    options = open_world(sid).sandbox_options().model_copy(update={"sandbox_id": sid})
    with lock:
        sandboxes[sid] = None
        while len(sandboxes) > MAX_SANDBOXES:
            old = next(iter(sandboxes))
            del sandboxes[old]
            gone = [c.case_id for c in cases.values() if c.sandbox_id == old]
            runs.forget(gone)
            for cid in gone:
                del cases[cid]
    return options


def known_sandbox(sandbox_id: str) -> str:
    """Only ids we handed out: anything else would let a visitor create companies without limit."""
    if sandbox_id not in sandboxes:
        raise HTTPException(404, "This practice company has expired. Start a new one.")
    return sandbox_id


@app.post("/api/sandbox/{sandbox_id}/steps", response_model=StepResult)
def step(s: FraudStep, sandbox_id: str = Depends(known_sandbox), _: str = Depends(fair("step"))):
    if len(s.text or "") > 1000:
        raise HTTPException(422, "Keep messages under 1,000 characters.")
    return open_world(sandbox_id).apply_fraud_step(s)


@app.post("/api/sandbox/{sandbox_id}/submit", response_model=SubmitResult)
def submit(sandbox_id: str = Depends(known_sandbox), payment_id: str = Body(embed=True)):
    try:
        case = service.open_case(payment_id, sandbox_id)
    except KeyError:
        raise HTTPException(404, "no such payment")
    with lock:
        cases.setdefault(case.case_id, case)
    return SubmitResult(case_id=case.case_id)


def saved_report(name: str, model):
    f = ROOT / "world" / "eval" / name
    return model.model_validate_json(f.read_text(encoding="utf-8")) if f.exists() else model()


@app.get("/api/eval", response_model=EvalReport)
def eval_report():
    return saved_report("report.json", EvalReport)


@app.get("/api/redteam", response_model=RedTeamReport)
def redteam_report():
    return saved_report("redteam.json", RedTeamReport)


@app.get("/api/access-risks", response_model=list[AccessRisk])
def access_risks():
    with lock:
        for risk_id, (_, when) in list(fixes.items()):
            if time.monotonic() - when >= RESET_AFTER:      # the company is shared: the next visitor starts fresh
                del fixes[risk_id]
        approved = dict(fixes)
    risks = open_world().access_risks()
    if not approved:
        return risks
    left = {r.risk_id for r in open_world().access_risks(approved.keys())}
    latest = list(approved.values())[-1][0]                 # one fix can close a second weak spot too
    return [r if r.risk_id in left else r.model_copy(update={"closed_by": approved.get(r.risk_id, (latest,))[0]}) for r in risks]


@app.post("/api/access-risks/{risk_id}/fix", response_model=list[AccessRisk])
def fix_access_risk(risk_id: str, approver: str = Body(embed=True), _: str = Depends(fair("step"))):
    if not approver.strip() or len(approver) > 100:
        raise HTTPException(422, "enter the approver's name")
    if risk_id not in {r.risk_id for r in open_world().access_risks()}:
        raise HTTPException(404, "no such weak spot")
    with lock:
        fixes.setdefault(risk_id, (" ".join(approver.split()), time.monotonic()))
    return access_risks()


if (ROOT / "frontend" / "dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True), name="frontend")

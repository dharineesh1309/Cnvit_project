"""HTTP API. Owner: Dharineesh. Contract: contract/API.md. Run: uvicorn backend.app:app --reload"""
from __future__ import annotations

import threading
import uuid
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend import service
from backend.runs import Runs
from contract.models import (AccessRisk, ActionResult, Case, Decision, EvalReport, FraudStep, RedTeamReport,
                             RunStarted, SandboxOptions, StepResult, SubmitResult)
from world import open_world

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI(title="TwoKeys")
cases: dict[str, Case] = {}                       # in memory, like runs: a restart gives a fresh demo
runs = Runs()
checked: set[str] = set()                         # payments already looked at for alerts
lock = threading.RLock()


def load_main_cases() -> None:
    with lock:
        for p in open_world().list_payments():
            if p.payment_id not in checked:
                case = service.triage(p.payment_id)
                checked.add(p.payment_id)
                if case:
                    cases[case.case_id] = case


def save(case: Case) -> None:
    with lock:
        cases[case.case_id] = case


def find(case_id: str) -> Case:
    load_main_cases()
    if case_id not in cases:
        raise HTTPException(404, "no such case")
    return cases[case_id]


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/cases", response_model=list[Case])
def list_cases():
    load_main_cases()
    return [c for c in cases.values() if c.sandbox_id is None]


@app.get("/api/cases/{case_id}", response_model=Case)
def get_case(case_id: str):
    return find(case_id)


@app.post("/api/cases/{case_id}/investigate", response_model=RunStarted)
def start(case_id: str):
    with lock:
        case = find(case_id)
        run = runs.start(case_id, lambda: service.run_events(case.payment.payment_id, case.sandbox_id), save)
        if case.status == "OPEN":
            save(case.model_copy(update={"status": "INVESTIGATING"}))
    return RunStarted(run_id=run.run_id)


@app.get("/api/runs/{run_id}/events")
def events(run_id: str):
    run = runs.by_id.get(run_id)
    if run is None:
        raise HTTPException(404, "no such run")
    lines = (f"data: {e.model_dump_json()}\n\n" if e else ": still working\n\n" for e in run.stream())
    return StreamingResponse(lines, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/cases/{case_id}/decision", response_model=Case)
def decide(case_id: str, d: Decision):
    with lock:                                    # whoever changes the status first wins, so actions run once
        case = find(case_id)
        if case.status != "AWAITING_APPROVAL":
            raise HTTPException(409, f"case is {case.status}")
        if not d.approver.strip():
            raise HTTPException(422, "enter the approver's name")
        if d.decision == "APPROVE" and (not d.action_ids or set(d.action_ids) - {a.action_id for a in case.actions}):
            raise HTTPException(422, "choose at least one of the proposed actions")
        case = case.model_copy(deep=True, update={"status": "ACTIONED" if d.decision == "APPROVE" else "REJECTED"})
        save(case)
    if d.decision == "APPROVE":
        for a in case.actions:
            if a.action_id in d.action_ids:
                try:
                    a.result = open_world(case.sandbox_id).apply_action(a.kind, a.target, a.reason)
                except Exception as e:
                    a.result = ActionResult(ok=False, kind=a.kind, target=a.target, detail=f"Failed ({type(e).__name__}). Nothing was confirmed.")
    return case


@app.post("/api/sandbox", response_model=SandboxOptions)
def new_sandbox():
    return open_world("sb" + uuid.uuid4().hex[:10]).sandbox_options()


@app.post("/api/sandbox/{sandbox_id}/steps", response_model=StepResult)
def step(sandbox_id: str, s: FraudStep):
    return open_world(sandbox_id).apply_fraud_step(s)


@app.post("/api/sandbox/{sandbox_id}/submit", response_model=SubmitResult)
def submit(sandbox_id: str, payment_id: str = Body(embed=True)):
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
    return open_world().access_risks()


if (ROOT / "frontend" / "dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True), name="frontend")

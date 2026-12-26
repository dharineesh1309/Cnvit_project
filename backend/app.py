"""HTTP API. Owner: Dharineesh. Contract: contract/API.md. Run: uvicorn backend.app:app --reload"""
from __future__ import annotations

import time
import uuid
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend import service
from contract.models import (AccessRisk, Case, Decision, EvalReport, FraudStep, RedTeamReport,
                             RunStarted, SandboxOptions, StepResult, SubmitResult)
from world import open_world

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI(title="TwoKeys")
cases: dict[str, Case] = {}                       # stand-in storage: resets on restart
runs: dict[str, str] = {}                         # run_id -> case_id


def load_main_cases() -> None:
    for p in open_world().list_payments():
        cid = service.case_id_for(p.payment_id)
        if cid not in cases:
            cases[cid] = service.open_case(p.payment_id)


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
    find(case_id)
    run_id = uuid.uuid4().hex[:12]
    runs[run_id] = case_id
    return RunStarted(run_id=run_id)


@app.get("/api/runs/{run_id}/events")
def events(run_id: str):
    if run_id not in runs:
        raise HTTPException(404, "no such run")
    case = find(runs[run_id])

    def stream():
        for e in service.run_events(case.payment.payment_id, case.sandbox_id):
            if e.type == "done" and cases[case.case_id].status == "OPEN":
                cases[case.case_id] = e.case
            yield f"data: {e.model_dump_json()}\n\n"
            time.sleep(0.4)
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/api/cases/{case_id}/decision", response_model=Case)
def decide(case_id: str, d: Decision):
    case = find(case_id)
    if case.status != "AWAITING_APPROVAL":
        raise HTTPException(409, f"case is {case.status}")
    if d.decision == "APPROVE":
        world = open_world(case.sandbox_id)
        for a in case.actions:
            if a.action_id in d.action_ids:
                a.result = world.apply_action(a.kind, a.target, a.reason)
    case.status = "ACTIONED" if d.decision == "APPROVE" else "REJECTED"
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
    cases[case.case_id] = case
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

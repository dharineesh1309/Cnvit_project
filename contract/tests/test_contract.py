"""Integration guard: runs in CI on every PR. Tests what crosses folders, not how it is built."""
import json
import re
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import BaseModel

from backend.app import app
from backend.service import investigate
from contract import models as m
from contract.world_api import TOOLS, World
from world import open_world

client = TestClient(app)
ARGS = {"employee_id": "E-01", "date": "2026-12-21", "account_id": "ravi.k", "device_id": "LT-07",
        "vendor_id": "V-01", "start": "2026-12-21T00:00:00+05:30", "end": "2026-12-21T23:59:59+05:30", "query": "login"}


def test_typescript_matches_python():
    ts = (Path(__file__).parents[1] / "types.ts").read_text(encoding="utf-8")
    blocks = {n: set(re.findall(r"^\s+(\w+)\??:", b, re.M)) for n, b in re.findall(r"interface (\w+) \{(.*?)\n\}", ts, re.S)}
    skip = {"Model", "ToolResult"}                       # not sent to the browser
    for name, cls in vars(m).items():
        if isinstance(cls, type) and issubclass(cls, BaseModel) and cls.__module__ == m.__name__ and name not in skip:
            assert blocks.get(name) == set(cls.model_fields), f"types.ts {name} differs from models.py"


def test_world_follows_contract():
    w = open_world()
    assert isinstance(w, World)
    assert w.list_payments()
    for p in w.list_payments():
        assert w.get_payment(p.payment_id) == p
    assert w.get_payment("nope") is None
    for tool, (_, required, _) in TOOLS.items():
        r = w.lookup(tool, {k: ARGS[k] for k in required})
        assert isinstance(r, m.ToolResult) and r.ok, f"{tool}: {r}"
        assert all(":" in x.ref for x in r.records)
    assert not w.lookup("drop_tables", {}).ok
    assert not w.lookup("get_employee", {}).ok           # bad args: an error, not an exception


def test_sandboxes_are_private():
    before = [p.model_dump() for p in open_world().list_payments()]
    sb = open_world("sb" + uuid.uuid4().hex[:8])
    pid = sb.list_payments()[0].payment_id
    assert sb.apply_action("HOLD_PAYMENT", pid, "test").ok
    assert sb.get_payment(pid).status == "HELD"
    assert [p.model_dump() for p in open_world().list_payments()] == before


def test_investigate_entry_point():
    pid = open_world().list_payments()[0].payment_id
    for mode in ("agent", "rules_only"):
        assert investigate(pid, mode=mode).verdict in ("VIOLATION", "CLEARED", "NEEDS_HUMAN")


def test_full_journey_over_http():
    """Judge plays the fraudster, the agent investigates, a human approves."""
    assert client.get("/api/health").json() == {"ok": True}
    main = [m.Case.model_validate(c) for c in client.get("/api/cases").json()]
    assert main and all(c.sandbox_id is None for c in main)
    assert client.get("/api/cases/nope").status_code == 404
    m.EvalReport.model_validate(client.get("/api/eval").json())
    m.RedTeamReport.model_validate(client.get("/api/redteam").json())
    assert all(m.AccessRisk.model_validate(r) for r in client.get("/api/access-risks").json())

    o = m.SandboxOptions.model_validate(client.post("/api/sandbox").json())
    thief = o.people[0].id
    maker = next(a for a in o.accounts if a.owner_id == thief)
    victim = next(a for a in o.accounts if a.owner_id != thief)
    laptop = next(d for d in o.devices if d.owner_id == thief)

    def step(kind, account, **kw):
        body = m.FraudStep(kind=kind, person_id=thief, as_account=account.id, device_id=laptop.id, **kw)
        return m.StepResult.model_validate(client.post(f"/api/sandbox/{o.sandbox_id}/steps", json=body.model_dump()).json())

    made = step("CREATE_PAYMENT", maker, vendor_id=o.vendors[0].id, amount=4000000)
    assert made.payment_id, made
    step("APPROVE_PAYMENT", victim, payment_id=made.payment_id)
    cid = client.post(f"/api/sandbox/{o.sandbox_id}/submit", json={"payment_id": made.payment_id}).json()["case_id"]

    assert client.post(f"/api/cases/{cid}/decision", json={"decision": "APPROVE", "approver": "x"}).status_code == 409
    run = client.post(f"/api/cases/{cid}/investigate").json()["run_id"]
    lines = client.get(f"/api/runs/{run}/events").text.splitlines()
    events = [m.StepEvent.model_validate(json.loads(x[6:])) for x in lines if x.startswith("data: ")]
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    assert events[-1].type == "done"

    case = m.Case.model_validate(client.get(f"/api/cases/{cid}").json())
    assert case.verdict
    known = {e.ref for e in case.evidence}
    assert all(set(r.refs) <= known for r in case.rules), "a rule cites evidence the case does not contain"
    if case.status == "AWAITING_APPROVAL":
        body = {"decision": "APPROVE", "approver": "Judge", "action_ids": [a.action_id for a in case.actions]}
        after = m.Case.model_validate(client.post(f"/api/cases/{cid}/decision", json=body).json())
        assert after.status == "ACTIONED" and all(a.result and a.result.ok for a in after.actions)
        assert client.post(f"/api/cases/{cid}/decision", json=body).status_code == 409
    assert cid not in [c["case_id"] for c in client.get("/api/cases").json()]

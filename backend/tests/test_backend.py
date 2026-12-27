import pytest

from backend import service
from backend.facts import Facts
from contract.models import EvidenceRecord, ToolResult


def test_unknown_payment(world):
    with pytest.raises(KeyError):
        service.investigate("nope")


def test_borrowed_login_story(world):
    case = service.investigate("P-01")
    r1 = next(r for r in case.rules if r.rule_id == "R1_SAME_PERSON")
    assert (case.verdict, case.status, r1.status) == ("VIOLATION", "AWAITING_APPROVAL", "FIRED")
    assert {"login:L-02", "leave:LV-01", "message:M-01"} <= set(r1.refs)
    assert [(a.kind, a.target) for a in case.actions] == [
        ("HOLD_PAYMENT", "P-01"), ("LOCK_ACCOUNT", "meena.i"), ("SEND_ALERT", "C-P-01")]
    assert all(a.result is None for a in case.actions)            # proposed, never done


def test_graph_and_citations_point_at_real_things(world):
    case = service.investigate("P-01")
    ids, refs = {n.id for n in case.graph.nodes}, {e.ref for e in case.evidence}
    assert len(ids) == len(case.graph.nodes)
    for e in case.graph.edges:
        assert {e.source, e.target} <= ids and set(e.refs) <= refs
    assert any(e.flagged for e in case.graph.edges)


def test_a_rule_never_takes_back_fired(world):
    fired = set()
    for e in service.run_events("P-01"):
        if e.rule:
            assert e.rule.status == "FIRED" or e.rule.rule_id not in fired
            fired |= {e.rule.rule_id} if e.rule.status == "FIRED" else set()
    assert fired


def test_broken_systems_mean_a_person_looks(world, monkeypatch):
    monkeypatch.setattr(world, "lookup", lambda tool, args: ToolResult(ok=False, tool=tool, error="timeout"))
    case = service.investigate("P-01")
    assert case.verdict == "NEEDS_HUMAN" and all(r.status == "UNKNOWN" for r in case.rules)


def test_found_nothing_is_citable_but_a_failure_is_not(world):
    f = Facts(world.get_payment("P-01"))
    args = {"employee_id": "E-02", "date": "2026-12-21"}
    assert f.add("get_door_access", args, ToolResult(ok=False, tool="get_door_access", error="down")) == []
    assert not f.looked("get_door_access", employee_id="E-02")
    assert f.add("get_door_access", args, ToolResult(ok=True, tool="get_door_access"))[0].ref in f.evidence
    assert f.looked("get_door_access", employee_id="E-02")


def test_only_the_same_makers_nearby_payments_to_that_supplier_count_as_one(world):
    p = world.payments["P-01"]
    for pid, change in {"P-02": {}, "P-03": {"created_by_account": "meena.i"}, "P-04": {"vendor_id": "V-02"},
                        "P-05": {"created_at": "2026-12-25T10:12:00+05:30"}}.items():
        world.payments[pid] = p.model_copy(update={"payment_id": pid, **change})
    assert [x.payment_id for x in service.start_facts(world, p).batch] == ["P-02"]
    case = service.investigate("P-01", mode="rules_only")
    assert {"payment:P-02"} < {n.id for n in case.graph.nodes} and "payment:P-02" in {e.ref for e in case.evidence}


def test_a_held_payment_can_be_held_again_by_the_next_visitor(world):
    world.payments["P-01"].status = "HELD"
    assert "HOLD_PAYMENT" in [a.kind for a in service.investigate("P-01", mode="rules_only").actions]


def test_a_hidden_login_still_raises_an_alert(world, monkeypatch):
    late = EvidenceRecord(ref="login:L-03", system="LOGIN", summary="x", data={
        "account_id": "meena.i", "device_id": "LT-09", "at": "2026-12-21T10:23:00+05:30"})
    real = world.lookup

    def lookup(tool, args):
        res = real(tool, args)
        if tool == "get_logins" and args["account_id"] == "meena.i":
            res.records.append(late)
        return res
    monkeypatch.setattr(world, "lookup", lookup)
    assert "R1_SAME_PERSON" in [r.rule_id for r in service.triage("P-01").rules]


def test_a_person_closes_a_weak_spot_and_it_opens_again_for_the_next_visitor(client, monkeypatch):
    from backend import app as app_module
    risk = client.get("/api/access-risks").json()[0]
    url = f"/api/access-risks/{risk['risk_id']}/fix"
    assert risk["closed_by"] is None and risk["fix"]
    assert client.post(url, json={"approver": "  "}).status_code == 422
    assert client.post("/api/access-risks/nope/fix", json={"approver": "Asha"}).status_code == 404
    assert client.get("/api/access-risks").json()[0]["closed_by"] is None       # nothing changes without a name
    assert client.post(url, json={"approver": " Asha  Rao "}).json()[0]["closed_by"] == "Asha Rao"
    assert client.post(url, json={"approver": "Someone else"}).json()[0]["closed_by"] == "Asha Rao"
    monkeypatch.setattr(app_module, "RESET_AFTER", 0)
    assert client.get("/api/access-risks").json()[0]["closed_by"] is None

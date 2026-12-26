import pytest

from backend import service
from backend.facts import Facts
from contract.fake_world import FakeWorld
from contract.models import ToolResult


@pytest.fixture
def world(monkeypatch):
    """These tests pin the borrowed-login story, so they use the stand-in company whatever world/ becomes."""
    w = FakeWorld()
    monkeypatch.setattr(service, "open_world", lambda sandbox_id=None: w)
    return w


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

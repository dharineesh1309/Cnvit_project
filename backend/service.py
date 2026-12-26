"""Investigation entry point. Owner: Dharineesh.

STAND-IN: always walks the same script over whatever open_world() returns, so Giri has a real
event stream and Sanjay has something to call. The real agent replaces the body, not the signatures.
"""
from __future__ import annotations

from typing import Iterator, Literal

from contract.models import (Case, EvidenceRecord, Graph, GraphEdge, GraphNode, ProposedAction,
                             RuleResult, StepEvent)
from world import open_world

Mode = Literal["agent", "rules_only"]


def case_id_for(payment_id: str, sandbox_id: str | None = None) -> str:
    return f"C-{payment_id}" + (f"-{sandbox_id}" if sandbox_id else "")


def open_case(payment_id: str, sandbox_id: str | None = None) -> Case:
    p = open_world(sandbox_id).get_payment(payment_id)
    if p is None:
        raise KeyError(payment_id)
    return Case(case_id=case_id_for(payment_id, sandbox_id), sandbox_id=sandbox_id, status="OPEN", payment=p,
                title=f"INR {p.amount:,} to {p.vendor_name}",
                rules=[RuleResult(rule_id="R1_SAME_PERSON", status="UNKNOWN",
                                  reason="Stand-in: needs investigation.")])


def run_events(payment_id: str, sandbox_id: str | None = None) -> Iterator[StepEvent]:
    world, case, seq = open_world(sandbox_id), open_case(payment_id, sandbox_id), 0
    p, found = case.payment, {}

    def ev(type_, **kw):
        nonlocal seq
        seq += 1
        return StepEvent(seq=seq, type=type_, source="recorded", **kw)

    yield ev("thought", text="Two accounts were used. I will check whether two people were.")
    day = p.created_at[:10]
    for tool, args in [("get_logins", {"account_id": p.created_by_account, "start": day, "end": day}),
                       ("get_logins", {"account_id": p.approved_by_account or "", "start": day, "end": day}),
                       ("get_device", {"device_id": "LT-07"}),
                       ("get_leave", {"employee_id": "E-02", "date": day})]:
        yield ev("tool_call", tool=tool, args=args)
        res = world.lookup(tool, args)
        found.update({r.ref: r for r in res.records})
        yield ev("tool_result", tool=tool, records=res.records, text=res.error or f"{len(res.records)} record(s)")
    evidence: list[EvidenceRecord] = list(found.values())
    graph = Graph(
        nodes=[GraphNode(id="E-01", kind="PERSON", label="Ravi Kumar", flagged=True),
               GraphNode(id="ravi.k", kind="ACCOUNT", label="ravi.k"),
               GraphNode(id="meena.i", kind="ACCOUNT", label="meena.i", flagged=True),
               GraphNode(id="LT-07", kind="DEVICE", label="Laptop LT-07", flagged=True),
               GraphNode(id=p.payment_id, kind="PAYMENT", label=case.title)],
        edges=[GraphEdge(source="E-01", target="LT-07", label="assigned"),
               GraphEdge(source="LT-07", target="ravi.k", label="logged in"),
               GraphEdge(source="LT-07", target="meena.i", label="logged in", flagged=True),
               GraphEdge(source="ravi.k", target=p.payment_id, label="created"),
               GraphEdge(source="meena.i", target=p.payment_id, label="approved", flagged=True)])
    yield ev("graph", graph=graph)
    rule = RuleResult(rule_id="R1_SAME_PERSON", status="FIRED", refs=list(found),
                      reason="Both accounts were used from Ravi's laptop while Meena was on leave.")
    yield ev("rule", rule=rule)
    done = case.model_copy(update=dict(
        status="AWAITING_APPROVAL", verdict="VIOLATION", rules=[rule], evidence=evidence, graph=graph,
        explanation="Stand-in explanation. " + rule.reason,
        actions=[ProposedAction(action_id="A-1", kind="HOLD_PAYMENT", target=p.payment_id, reason="Stop the money."),
                 ProposedAction(action_id="A-2", kind="LOCK_ACCOUNT", target=p.approved_by_account or "-", reason="Borrowed login."),
                 ProposedAction(action_id="A-3", kind="SEND_ALERT", target=case.case_id, reason="Tell the controller.")]))
    yield ev("verdict", case=done, text=done.explanation)
    yield ev("done", case=done)


def investigate(payment_id: str, sandbox_id: str | None = None, mode: Mode = "agent") -> Case:
    if mode == "rules_only":
        return open_case(payment_id, sandbox_id).model_copy(update={"verdict": "NEEDS_HUMAN"})
    return [e for e in run_events(payment_id, sandbox_id)][-1].case

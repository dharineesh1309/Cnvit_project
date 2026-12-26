"""Investigation entry point. Owner: Dharineesh.

Today: a rules-guided run with no LLM, labelled `recorded`. Next: the LLM chooses the lookups instead of plan.py.
The verdict always comes from rules.py.
"""
from __future__ import annotations

from typing import Iterator, Literal

from backend import rules
from backend.facts import Facts, key, when
from backend.plan import next_lookup
from contract.models import Case, Graph, GraphEdge, GraphNode, ProposedAction, RuleResult, StepEvent, Verdict
from world import open_world

Mode = Literal["agent", "rules_only"]
MAX_LOOKUPS = 30                                  # a stop for bad data, not a budget
ASK = {"get_account": "Whose account is {account_id}?", "get_logins": "Where was {account_id} used from?",
       "get_employee": "Who is {employee_id}, and do they still work here?", "get_device": "Whose device is {device_id}?",
       "get_leave": "Was {employee_id} on leave that day?", "get_door_access": "Did {employee_id} come to the office?",
       "search_messages": "Did anyone share a login?", "get_vendor_changes": "Did the supplier's details change recently?",
       "get_approval_policy": "Who has to approve this amount?"}


def case_id_for(payment_id: str, sandbox_id: str | None = None) -> str:
    return f"C-{payment_id}" + (f"-{sandbox_id}" if sandbox_id else "")


def open_case(payment_id: str, sandbox_id: str | None = None) -> Case:
    p = open_world(sandbox_id).get_payment(payment_id)
    if p is None:
        raise KeyError(payment_id)
    return Case(case_id=case_id_for(payment_id, sandbox_id), sandbox_id=sandbox_id, status="OPEN", payment=p,
                title=f"INR {p.amount:,} to {p.vendor_name}")


def build_graph(f: Facts, results: list[RuleResult]) -> Graph:
    """People, accounts, devices and the payment, drawn only from records found so far."""
    p, nodes, edges = f.payment, {}, []
    hot = {ref for r in results if r.status == "FIRED" for ref in r.refs}

    def node(kind, id_, label, flagged=False):
        nid = f"{kind.lower()}:{id_}"
        old = nodes.get(nid)
        nodes[nid] = GraphNode(id=nid, kind=kind, label=label, flagged=flagged or bool(old and old.flagged))
        return nid

    def edge(a, b, label, *refs):
        edges.append(GraphEdge(source=a, target=b, label=label, refs=list(refs), flagged=bool(hot & set(refs))))

    pay = node("PAYMENT", p.payment_id, f"INR {p.amount:,}", f.payment_ref in hot)
    vendor = node("VENDOR", p.vendor_id, p.vendor_name)
    edge(pay, vendor, "pays", f.payment_ref)
    for account, at, did in ((p.created_by_account, p.created_at, "created"), (p.approved_by_account, p.approved_at, "approved")):
        if not account:
            continue
        acc = node("ACCOUNT", account, account)
        edge(acc, pay, did, f.payment_ref)
        owner, oref = f.owner(account)
        if owner:
            emp = f.employee(owner)
            edge(node("PERSON", owner, f.name(owner), bool(emp and emp.ref in hot)), acc, "owns", *oref)
        s = f.session(account, when(at))
        if s and s.data.get("device_id"):
            edge(node("DEVICE", s.data["device_id"], str(s.data["device_id"]), s.ref in hot), acc, "logged in", s.ref)
    for r in f.find("get_device"):
        dev, person = f"device:{r.data.get('device_id')}", f"person:{r.data.get('employee_id')}"
        if dev in nodes and person in nodes:
            edge(person, dev, "assigned", r.ref)
    for r in f.find("get_vendor_changes", vendor_id=p.vendor_id):
        if "bank" in str(r.data.get("field", "")).lower() and r.data.get("account_id"):
            edge(node("ACCOUNT", r.data["account_id"], str(r.data["account_id"]), r.ref in hot), vendor, "changed bank details", r.ref)
    return Graph(nodes=list(nodes.values()), edges=edges)


def propose(f: Facts, results: list[RuleResult], verdict: Verdict, case_id: str) -> list[ProposedAction]:
    """What a person is asked to approve. Nothing here is carried out until they do."""
    if verdict == "CLEARED":
        return []
    p, todo = f.payment, []
    if p.status in ("PENDING", "APPROVED"):
        todo.append(("HOLD_PAYMENT", p.payment_id, "Stop the money until someone has checked."))
    fired = {r.rule_id: r for r in results if r.status == "FIRED"}
    if "R1_SAME_PERSON" in fired and p.approved_by_account and p.approved_by_account != p.created_by_account:
        todo.append(("LOCK_ACCOUNT", p.approved_by_account, "This login appears to have been used by someone else."))
    if "R2_LEAVER_ACCESS" in fired:
        for r in f.find("get_account"):
            if r.ref in fired["R2_LEAVER_ACCESS"].refs:
                todo.append(("LOCK_ACCOUNT", r.data["account_id"], "Its owner has left the company."))
    todo.append(("SEND_ALERT", case_id, "Tell the finance controller."))
    unique = {(kind, target): reason for kind, target, reason in reversed(todo)}
    ordered = [(k, t, unique[k, t]) for k, t in dict.fromkeys((k, t) for k, t, _ in todo)]
    return [ProposedAction(action_id=f"A-{i}", kind=k, target=t, reason=why) for i, (k, t, why) in enumerate(ordered, 1)]


def explain(results: list[RuleResult], verdict: Verdict) -> str:
    want = {"VIOLATION": "FIRED", "NEEDS_HUMAN": "UNKNOWN", "CLEARED": "NOT_FIRED"}[verdict]
    lead = {"VIOLATION": "This payment breaks company rules.", "NEEDS_HUMAN": "The records can't settle this, so a person needs to look.",
            "CLEARED": "Nothing here breaks a rule."}[verdict]
    return " ".join([lead, *(r.reason for r in results if r.status == want)])


def close(case: Case, f: Facts) -> Case:
    results = rules.evaluate(f)
    verdict = rules.verdict(results)
    return case.model_copy(update=dict(
        status="CLEARED" if verdict == "CLEARED" else "AWAITING_APPROVAL", verdict=verdict, rules=results,
        evidence=list(f.evidence.values()), graph=build_graph(f, results), explanation=explain(results, verdict),
        actions=propose(f, results, verdict, case.case_id)))


def run_events(payment_id: str, sandbox_id: str | None = None) -> Iterator[StepEvent]:
    world, case, seq = open_world(sandbox_id), open_case(payment_id, sandbox_id), 0
    f, failed = Facts(case.payment), set()

    def ev(type_, **kw):
        nonlocal seq
        seq += 1
        return StepEvent(seq=seq, type=type_, source="recorded", **kw)

    yield ev("thought", text="Checking who really made and approved this payment.", records=list(f.evidence.values()))
    graph, settled = None, {}
    for _ in range(MAX_LOOKUPS):
        step = next_lookup(f, failed)
        if step is None:
            break
        tool, args = step
        yield ev("tool_call", tool=tool, args=args, text=ASK[tool].format_map(args))
        res = world.lookup(tool, args)
        if not res.ok:
            failed.add(key(tool, args))
        shown = f.add(tool, args, res)
        yield ev("tool_result", tool=tool, records=shown,
                 text=f"Lookup failed: {res.error}" if not res.ok else f"{len(res.records)} record(s)")
        results = rules.evaluate(f)
        for r in results:
            if r.status == "FIRED" and settled.get(r.rule_id) != r:
                settled[r.rule_id] = r
                yield ev("rule", rule=r, text=r.reason)
        now = build_graph(f, results)
        if now != graph:
            graph = now
            yield ev("graph", graph=graph)
    done = close(case, f)
    for r in done.rules:
        if settled.get(r.rule_id) != r:
            yield ev("rule", rule=r, text=r.reason)
    yield ev("graph", graph=done.graph)
    yield ev("verdict", case=done, text=done.explanation)
    yield ev("done", case=done)


def investigate(payment_id: str, sandbox_id: str | None = None, mode: Mode = "agent") -> Case:
    # Both modes are the same until the LLM loop lands: there is no agent result to report yet.
    return [e for e in run_events(payment_id, sandbox_id)][-1].case

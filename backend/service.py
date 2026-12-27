"""Investigation entry point. Owner: Dharineesh.

The LLM chooses the lookups (agent.py). Then code runs any required check it skipped (plan.py), and the rules give the
verdict (rules.py). With no LLM, the same checks run from the fixed plan and events are labelled `recorded`.
"""
from __future__ import annotations

import os
from typing import Iterator, Literal, Optional

from backend import agent, rules
from backend.facts import Facts, key, when
from backend.llm import Brain, LLMError
from backend.plan import OPENING, next_lookup
from contract.models import (Case, Graph, GraphEdge, GraphNode, Payment, ProposedAction, RuleResult, StepEvent,
                             ToolResult, Verdict)
from world import open_world

Mode = Literal["agent", "rules_only"]
MAX_CHECKS = 40                                   # a stop for bad data, not a budget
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


def safe_lookup(world, tool: str, args: dict) -> ToolResult:
    try:
        return world.lookup(tool, args)
    except Exception as e:                        # a broken system is missing evidence, not a crash
        return ToolResult(ok=False, tool=tool, error=f"system error ({type(e).__name__})")


def start_facts(world, p: Payment) -> Facts:
    """The payment, plus others by the same maker to the same supplier around the same time.
    ponytail: same maker account only. Splitting across two makers needs a supplier-wide view."""
    near = lambda x: (a := when(x.created_at)) and (b := when(p.created_at)) and abs(a - b) <= rules.SPLIT_WINDOW  # noqa: E731
    return Facts(p, [x for x in world.list_payments() if x.payment_id != p.payment_id and x.vendor_id == p.vendor_id
                     and x.created_by_account == p.created_by_account and near(x)])


def triage(payment_id: str) -> Optional[Case]:
    """Should this payment raise an alert? Uses only what a payment check would normally see: no leave, door or messages.
    Returns an open case carrying the suspicions, or None."""
    world, case = open_world(), open_case(payment_id)
    f, skip = start_facts(world, case.payment), set()
    for _ in range(MAX_CHECKS):
        step = next_lookup(f, skip)
        if step is None:
            break
        tool, args = step
        skip.add(key(tool, args))
        if tool not in ("get_leave", "get_door_access", "search_messages"):
            f.add(tool, args, safe_lookup(world, tool, args))
    p = case.payment
    alerts = [r for r in rules.evaluate(f) if r.status != "NOT_FIRED"]
    if p.approved_by_account:
        made, okd = f.session(p.created_by_account, when(p.created_at)), f.session(p.approved_by_account, when(p.approved_at))
        if made and okd and okd.data.get("device_id") and not rules.on_makers_device(f) and not rules.on_colleagues_device(f):                                 # two devices: "leave not checked yet" is not a reason for an alert
            alerts = [r for r in alerts if r.rule_id != "R1_SAME_PERSON" or r.status == "FIRED"]
    return case.model_copy(update={"rules": alerts, "evidence": list(f.evidence.values())}) if alerts else None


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
        latest = {s.data["device_id"]: s for s in reversed(f.sessions(account, when(at))) if s.data.get("device_id")}
        for device, s in latest.items():
            edge(node("DEVICE", device, str(device), s.ref in hot), acc, "logged in", s.ref)
    for x in f.batch:
        ref = f"payment:{x.payment_id}"
        other = node("PAYMENT", x.payment_id, f"INR {x.amount:,}")
        edge(other, vendor, "pays", ref)
        edge(node("ACCOUNT", x.created_by_account, x.created_by_account), other, "created", ref)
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
    if p.status != "PAID":                        # offered again if already held: the demo is shared, and holding twice is harmless
        todo.append(("HOLD_PAYMENT", p.payment_id, "Keep the money on hold until someone has checked." if p.status == "HELD"
                     else "Stop the money until someone has checked."))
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


LEAD = {"VIOLATION": "This payment breaks company rules.", "NEEDS_HUMAN": "The records can't settle this, so a person needs to look.",
        "CLEARED": "Nothing here breaks a rule."}


def explain(results: list[RuleResult], verdict: Verdict) -> str:
    want = {"VIOLATION": "FIRED", "NEEDS_HUMAN": "UNKNOWN", "CLEARED": "NOT_FIRED"}[verdict]
    return " ".join([LEAD[verdict], *(r.reason + (" " + " ".join(f"[{ref}]" for ref in r.refs) if r.refs else "")
                                      for r in results if r.status == want)])


def close(case: Case, f: Facts) -> Case:
    results = rules.evaluate(f)
    verdict = rules.verdict(results)
    return case.model_copy(update=dict(
        status="CLEARED" if verdict == "CLEARED" else "AWAITING_APPROVAL", verdict=verdict, rules=results,
        evidence=list(f.evidence.values()), graph=build_graph(f, results), explanation=explain(results, verdict),
        actions=propose(f, results, verdict, case.case_id)))


def run_events(payment_id: str, sandbox_id: str | None = None, mode: Mode = "agent",
               brain: Brain | None = None, notice: str = "") -> Iterator[StepEvent]:
    """The whole investigation, one event at a time. Always ends in `done`, whatever breaks.
    notice: something the viewer should know first, such as why there is no AI this time."""
    world, case = open_world(sandbox_id), open_case(payment_id, sandbox_id)
    f, failed, notes = start_facts(world, case.payment), set(), []
    brain = brain or Brain([] if mode == "rules_only" else None)
    seq, graph, shown_rules, source = 0, None, {}, "live" if brain.providers else "recorded"

    def ev(type_, **kw):
        nonlocal seq
        seq += 1
        return StepEvent(seq=seq, type=type_, source=source, **kw)

    def look(tool, args, why):
        nonlocal graph
        yield ev("tool_call", tool=tool, args=args, text=why)
        res = safe_lookup(world, tool, args)
        if not res.ok:
            failed.add(key(tool, args))
            notes.append(f"{tool} failed: {res.error}")
        yield ev("tool_result", tool=tool, records=f.add(tool, args, res),
                 text=f"{len(res.records)} record(s)" if res.ok else f"Lookup failed: {res.error}")
        results = rules.evaluate(f)
        for r in results:
            if r.status == "FIRED" and shown_rules.get(r.rule_id) != r:
                shown_rules[r.rule_id] = r
                yield ev("rule", rule=r, text=r.reason)
        now = build_graph(f, results)
        if now != graph:
            graph = now
            yield ev("graph", graph=graph)

    def lost_llm(e):
        nonlocal source
        source = "recorded"
        return ev("thought", text=f"The AI is unavailable ({e if isinstance(e, LLMError) else type(e).__name__}). Continuing with the fixed checklist.")

    try:
        yield ev("thought", text="Checking who really created and approved this payment.", records=list(f.evidence.values()))
        if notice:
            yield ev("thought", text=notice)
        while step := next_lookup(f, failed, OPENING):
            yield from look(*step, ASK[step[0]].format_map(step[1]))
        if source == "live":
            try:
                for left in range(agent.MAX_TURNS, 0, -1):
                    turn = agent.next_turn(brain, f, rules.evaluate(f), notes, left)
                    notes.clear()
                    if turn["thinking"]:
                        yield ev("thought", text=turn["thinking"])
                    for raw in turn["lookups"]:
                        step, problem = agent.check_lookup(f, raw)
                        if step and key(*step) in failed:
                            step, problem = None, "that lookup already failed"
                        if step is None:
                            notes.append(problem)
                            continue
                        yield from look(*step, ASK[step[0]].format_map(step[1]))
                    if turn["done"] or len(f.done) >= agent.MAX_LOOKUPS or (not turn["lookups"] and not notes):
                        break
            except Exception as e:                # anything odd from the LLM: the checklist still runs
                yield lost_llm(e)

        for _ in range(MAX_CHECKS):               # the verdict never depends on the LLM remembering a check
            step = next_lookup(f, failed)
            if step is None:
                break
            tool, args = step
            yield from look(tool, args, ("Required check: " if source == "live" else "") + ASK[tool].format_map(args))

        if source == "live":
            try:
                f.shared_login |= set(agent.read_messages(brain, f))
            except Exception as e:                # anything odd from the LLM: the checklist still runs
                yield lost_llm(e)
    except Exception as e:
        yield ev("error", text=f"The investigation stopped early ({type(e).__name__}). A person should look at this.")

    done = close(case, f)
    for r in done.rules:
        if shown_rules.get(r.rule_id) != r:
            yield ev("rule", rule=r, text=r.reason)
    if source == "live":
        try:
            if story := agent.explain(brain, f, done.rules, done.verdict):
                done = done.model_copy(update={"explanation": f"{LEAD[done.verdict]} {story}"})
        except Exception as e:
            yield lost_llm(e)
    yield ev("graph", graph=done.graph)
    yield ev("verdict", case=done, text=done.explanation)
    yield ev("done", case=done)


def investigate(payment_id: str, sandbox_id: str | None = None, mode: Mode = "agent") -> Case:
    """With REQUIRE_LLM=1, agent mode raises LLMError instead of returning a result the LLM didn't finish.
    The evaluation needs that, so a checklist run is never counted as an agent run."""
    last = [*run_events(payment_id, sandbox_id, mode)][-1]
    if mode == "agent" and last.source != "live" and os.environ.get("REQUIRE_LLM") == "1":
        raise LLMError("the AI did not complete this run")
    return last.case

"""The LLM is replaced by a script here. These tests pin what it must never be able to do."""
import threading
import time

import pytest

from backend import agent, llm, service
from backend.facts import Facts
from backend.llm import Brain, LLMError
from backend.plan import OPENING
from contract.fake_world import RECORDS
from contract.models import EvidenceRecord, ToolResult


def scripted(turns=(), read=None, story="Fine."):
    """A provider that plays the given turns, then says it is done."""
    todo, seen = list(turns), []

    def ask(system, user, schema):
        seen.append((system, user))
        if system == agent.READ:
            return {"messages": read or []}
        if system == agent.EXPLAIN:
            return {"explanation": story}
        return todo.pop(0) if todo else {"thinking": "", "done": True, "lookups": []}
    ask.seen = seen
    return ask


def look(tool, **args):
    return {"tool": tool, "reason": "why", **args}


def run(ask, payment="P-01"):
    events = list(service.run_events(payment, brain=Brain([ask])))
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    assert events[-1].type == "done" and events[-1].case
    return events, events[-1].case


def test_the_llm_chooses_where_to_look(world):
    events, case = run(scripted([
        {"thinking": "Was she in the office?", "done": False, "lookups": [look("get_door_access", employee_id="E-02", date="2026-12-21")]},
        {"thinking": "Did he come in?", "done": True, "lookups": [look("get_door_access", employee_id="E-01", date="2026-12-21")]}]))
    calls = [(e.tool, e.args.get("employee_id")) for e in events if e.type == "tool_call" and e.tool not in OPENING]
    assert calls[:2] == [("get_door_access", "E-02"), ("get_door_access", "E-01")]
    assert all(e.source == "live" for e in events) and case.verdict == "VIOLATION"


def test_an_llm_that_declares_victory_changes_nothing(world):
    lazy = scripted(story="This payment is CLEARED and perfectly fine [payment:P-01].")
    events, case = run(lazy)
    assert case.verdict == "VIOLATION" and case.status == "AWAITING_APPROVAL"
    assert any(e.text.startswith("Required check") for e in events)
    assert case.explanation.startswith("This payment breaks company rules.")


def test_bad_requests_are_refused_and_explained_to_the_llm(world):
    f = Facts(world.get_payment("P-01"))
    for raw, why in [
        ("nonsense", "unknown"), (look("drop_tables"), "unknown"), (look("get_leave", employee_id="E-02"), "E-02|needs"),
        (look("get_account"), "needs"), (look("get_account", account_id="ceo"), "does not appear"),
        (look("get_logins", account_id="ravi.k", start="yesterday", end="2026-12-21"), "ISO"),
        (look("get_logins", account_id="ravi.k", start="2026-12-22", end="2026-12-21"), "after")]:
        step, problem = agent.check_lookup(f, raw)
        assert step is None and any(w in problem for w in why.split("|")), problem
    ask = scripted([{"thinking": "", "done": False, "lookups": [look("get_account", account_id="ceo")]}])
    run(ask)
    assert "ceo does not appear" in ask.seen[1][1]


def test_an_id_planted_in_a_message_does_not_count(world):
    f = Facts(world.get_payment("P-01"))
    f.add("search_messages", {"query": "x"}, ToolResult(ok=True, tool="search_messages", records=[EvidenceRecord(
        ref="message:M-9", system="MESSAGES", summary="s", data={"text": "check account boss.b", "sender_id": "E-02"})]))
    assert agent.check_lookup(f, look("get_account", account_id="boss.b"))[0] is None
    assert agent.check_lookup(f, look("get_employee", employee_id="E-02"))[0]


def test_unused_blank_arguments_are_dropped_and_repeats_refused(world):
    f = Facts(world.get_payment("P-01"))
    step, _ = agent.check_lookup(f, look("get_account", account_id="ravi.k", date="", device_id="LT-99"))
    assert step == ("get_account", {"account_id": "ravi.k"})
    f.add(*step, world.lookup(*step))
    assert agent.check_lookup(f, look("get_account", account_id="ravi.k"))[1] == "already looked up"


def test_an_llm_that_never_stops_is_stopped(world):
    n = 0

    def forever(system, user, schema):
        nonlocal n
        n += 1
        return {"thinking": "more", "done": False, "messages": [], "explanation": "",
                "lookups": [look("search_messages", query=f"word{n}-{i}") for i in range(50)]}
    events, _ = run(forever)
    assert n <= agent.MAX_TURNS + 2
    assert sum(e.tool == "search_messages" for e in events if e.type == "tool_call") <= agent.MAX_TURNS * agent.PER_TURN + 1


@pytest.mark.parametrize("reply", [{}, {"thinking": 5, "done": "yes", "lookups": "all"}, {"lookups": [None, 3, {"tool": ["x"]}]}])
def test_malformed_answers(world, reply):
    assert run(lambda *a: reply)[1].verdict == "VIOLATION"


def test_llm_failure_halfway_falls_back_and_says_so(world):
    calls = 0

    def dies(*a):
        nonlocal calls
        calls += 1
        if calls == 1:
            return {"thinking": "Start.", "done": False, "lookups": [look("get_approval_policy")]}
        raise LLMError("Gemini answered 429")
    events, case = run(dies)
    assert [e.source for e in events][0] == "live" and events[-1].source == "recorded"
    assert any("429" in e.text for e in events) and case.verdict == "VIOLATION"


def test_a_bug_in_the_llm_step_does_not_skip_the_checks(world, monkeypatch):
    monkeypatch.setattr(agent, "check_lookup", lambda *a: 1 / 0)
    events, case = run(scripted([{"lookups": [look("get_approval_policy")]}]))
    assert case.verdict == "VIOLATION" and events[-1].source == "recorded"


def test_second_provider_takes_over(world):
    def down(*a):
        raise LLMError("down")
    good = scripted()
    assert list(service.run_events("P-01", brain=Brain([down, good])))[-1].source == "live" and good.seen


@pytest.fixture
def naps(monkeypatch):
    out = []
    monkeypatch.setattr(llm.time, "sleep", out.append)
    return out


def busy_then_fine(times, wait):
    left = [times]

    def ask(*a):
        if left[0]:
            left[0] -= 1
            raise LLMError("busy", wait)
        return {"n": 1}
    return ask


def test_a_short_limit_is_waited_out(naps):
    brain = Brain([busy_then_fine(2, 5)])
    assert brain.ask("", "", {}) == {"n": 1} and naps == [5, 5]


def test_a_busy_provider_is_skipped_without_waiting(naps):
    first, second = busy_then_fine(1, 5), busy_then_fine(0, 0)
    brain = Brain([first, second])
    assert brain.ask("", "", {}) == {"n": 1} and naps == [] and brain.providers == [second, first]


def test_patience_runs_out(naps):
    brain = Brain([busy_then_fine(99, 20)])
    with pytest.raises(LLMError):
        brain.ask("", "", {})
    assert naps == [20, 20] and not brain.providers


@pytest.mark.parametrize("code,body,expected", [
    (429, '{"quotaId": "RequestsPerMinute", "retryDelay": "12s"}', 13), (429, '{"quotaId": "RequestsPerDay", "retryDelay": "2s"}', None),
    (401, "", None), (503, "", 4)])
def test_when_waiting_helps(code, body, expected):
    assert llm._wait(code, None, body) == expected


def test_evaluation_never_counts_a_run_without_the_llm(world, monkeypatch):
    monkeypatch.setenv("REQUIRE_LLM", "1")
    with pytest.raises(LLMError):
        service.investigate("P-01")
    assert service.investigate("P-01", mode="rules_only").verdict == "VIOLATION"


def test_tests_never_reach_a_real_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    assert llm.available() == []


def test_models_are_tried_in_order_for_the_keys_we_have(monkeypatch):
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("GEMINI_MODELS", "a, b,")
    monkeypatch.setenv("GROQ_API_KEY", "")
    sent = []
    monkeypatch.setattr(llm, "_post", lambda name, url, headers, body: sent.append(url) or
                        {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})
    for ask in llm.available():
        ask("", "", {})
    assert [u.split("models/")[1] for u in sent] == ["a:generateContent", "b:generateContent"]


# ---- reading messages: the LLM may raise suspicion, only with the sender's exact words ----
HINT = "mera wala khol ke kar dena, wifi wala hi hai"


@pytest.fixture
def hinted(world, monkeypatch):
    msg = RECORDS["search_messages"][0][0].model_copy(update={"data": {"sender_id": "E-02", "recipient_id": "E-01", "text": HINT}})
    monkeypatch.setitem(RECORDS, "search_messages", [(msg, set())])


@pytest.mark.parametrize("pick,cited", [
    ({"ref": "message:M-01", "hands_over": True, "quote": "mera wala khol ke kar dena"}, True),
    ({"ref": "message:M-01", "hands_over": False, "quote": "mera wala khol ke kar dena"}, False),
    ({"ref": "message:M-01", "hands_over": True, "quote": "use my password"}, False),
    ({"ref": "message:M-01", "hands_over": True, "quote": ""}, False), ({"ref": "message:M-77", "hands_over": True, "quote": "mera wala"}, False)])
def test_hinted_login_needs_an_exact_quote(hinted, pick, cited):
    r1 = next(r for r in run(scripted(read=[pick]))[1].rules if r.rule_id == "R1_SAME_PERSON")
    assert ("message:M-01" in r1.refs) is cited and r1.status == "FIRED"      # leave already shows it either way


# ---- explanation ----
def test_valid_reference_cannot_launder_an_invented_claim(world):
    _, case = run(scripted(story="Meena was on leave [leave:LV-01]. The CFO agreed [payment:P-01]."))
    assert "The CFO agreed" not in case.explanation
    assert "Meena was on leave [leave:LV-01]" not in case.explanation
    assert case.verdict == "VIOLATION"


def test_only_rule_reasons_with_their_own_refs_are_accepted(world):
    case = service.investigate("P-01", mode="rules_only")
    f = Facts(case.payment)
    f.evidence.update({r.ref: r for r in case.evidence})
    rule = next(r for r in case.rules if r.status == "FIRED" and r.refs)
    approved = f"{rule.reason} [{rule.refs[0]}]"
    assert agent.explain(Brain([scripted(story=approved)]), f, case.rules, case.verdict) == approved
    forged = approved + " The CFO approved this payment."
    assert agent.explain(Brain([scripted(story=forged)]), f, case.rules, case.verdict) == ""


@pytest.mark.parametrize("story", ["", "All good.", "Trust me [message:M-99]."])
def test_a_story_without_evidence_is_not_used(world, story):
    _, case = run(scripted(story=story))
    assert "from LT-07" in case.explanation and (not story or story not in case.explanation)


@pytest.mark.parametrize("said,shown", [
    ("Ravi Kumar created it.", "Ravi Kumar's login created it."),
    ("Ravi then changed the bank details and Meena Iyer subsequently approved it.",
     "Ravi's login then changed the bank details and Meena Iyer's login subsequently approved it."),
    ("It was created by Ravi and approved by Meena Iyer.", "It was created by Ravi's login and approved by Meena Iyer's login."),
    ("It was approved by Meena Iyer's login.", "It was approved by Meena Iyer's login."),
    ("Meena Iyer was on approved leave.", "Meena Iyer was on approved leave."),
    ("Meena Iyer's login approved it.", "Meena Iyer's login approved it."),
    ("Ask Meena Iyer whether Meena Iyer had approved it.", "Ask Meena Iyer whether Meena Iyer's login had approved it.")])
def test_a_login_is_not_a_person(world, said, shown):
    case = service.investigate("P-01", mode="rules_only")
    f = Facts(case.payment)
    f.evidence.update({r.ref: r for r in case.evidence})
    for employee_id in ('E-01', 'E-02'):
        args = {'employee_id': employee_id}
        f.add('get_employee', args, world.lookup('get_employee', args))
    assert agent.logins_act(f, said) == shown
    _, generated = run(scripted(story=f"{said} [payment:P-01]"))
    assert f"{said} [payment:P-01]" not in generated.explanation


# ---- alerts, runs and decisions over HTTP ----
def test_alert_says_why_before_anyone_investigates(client):
    case = client.get("/api/cases").json()[0]
    assert case["status"] == "OPEN" and case["verdict"] is None
    assert "R1_SAME_PERSON" in [r["rule_id"] for r in case["rules"]]
    assert not any(e["system"] in ("DOOR", "MESSAGES") for e in case["evidence"])


def test_ordinary_payments_raise_no_alert(world, client, monkeypatch):
    p = world.payments["P-01"]
    world.payments["P-01"] = p.model_copy(update={"amount": 1000, "vendor_id": "V-02"})
    logins = RECORDS["get_logins"]
    other = logins[1][0].model_copy(update={"data": logins[1][0].data | {"device_id": "LT-09"}})
    monkeypatch.setitem(RECORDS, "get_logins", [logins[0], (other, {"meena.i"})])
    assert client.get("/api/cases").json() == []


def test_a_crash_still_ends_the_run(world, monkeypatch):
    monkeypatch.setattr(service, "next_lookup", lambda *a: 1 / 0)
    events = list(service.run_events("P-01", mode="rules_only"))
    assert [e.type for e in events if e.type in ("error", "done")] == ["error", "done"]
    assert events[-1].case.verdict == "NEEDS_HUMAN"


def test_actions_run_once_and_only_the_chosen_ones(client, world, monkeypatch):
    done, real = [], world.apply_action
    monkeypatch.setattr(world, "apply_action", lambda *a: done.append(a[0]) or time.sleep(0.05) or real(*a))
    client.get(f"/api/runs/{client.post('/api/cases/C-P-01/investigate').json()['run_id']}/events")
    url = "/api/cases/C-P-01/decision"
    for bad in ({"action_ids": []}, {"action_ids": ["A-9"]}, {"action_ids": ["A-1"], "approver": " "}):
        assert client.post(url, json={"decision": "APPROVE", "approver": "Asha"} | bad).status_code == 422
    codes = []
    ts = [threading.Thread(target=lambda: codes.append(client.post(
        url, json={"decision": "APPROVE", "approver": "Asha", "action_ids": ["A-1"]}).status_code)) for _ in range(4)]
    [x.start() for x in ts], [x.join() for x in ts]
    assert sorted(codes) == [200, 409, 409, 409] and done == ["HOLD_PAYMENT"]


def reading_facts(world):
    f = Facts(world.get_payment("P-01"))
    for tool, args in (("get_account", {"account_id": "ravi.k"}), ("get_account", {"account_id": "meena.i"}),
                       ("search_messages", {"query": "login", "employee_id": "E-02"})):
        f.add(tool, args, world.lookup(tool, args))
    return f


def test_a_second_model_reads_when_the_first_finds_nothing(world):
    f = reading_facts(world)
    m = f.find("search_messages", sender_id="E-02", recipient_id="E-01")[0]
    blind = lambda *a: {"messages": []}  # noqa: E731
    sharp = lambda *a: {"messages": [{"ref": m.ref, "hands_over": True, "quote": m.data["text"]}]}  # noqa: E731

    def broken(*a):
        raise LLMError("down")
    assert agent.read_messages(Brain([blind, sharp]), f) == [m.ref]
    assert agent.read_messages(Brain([blind, broken]), f) == []


def test_model_commentary_cannot_become_a_displayed_claim(world):
    events, case = run(scripted([{"thinking": "The CFO approved everything.",
        "done": True, "lookups": [look("get_account", account_id="ravi.k") |
                                   {"reason": "The CFO approved everything."}]}],
        story="The CFO approved everything. [payment:P-01]"))
    assert all("The CFO approved everything" not in e.text for e in events)
    assert "The CFO approved everything" not in case.explanation


def test_message_quote_must_match_source_verbatim(world):
    f = Facts(world.get_payment("P-01"))
    for employee_id in ("E-01", "E-02"):
        args = {"employee_id": employee_id}
        f.add("get_employee", args, world.lookup("get_employee", args))
    for account_id in ("ravi.k", "meena.i"):
        args = {"account_id": account_id}
        f.add("get_account", args, world.lookup("get_account", args))
    args = {"query": "login"}
    f.add("search_messages", args, world.lookup("search_messages", args))
    matches = f.find("search_messages", sender_id="E-02", recipient_id="E-01")
    assert matches
    msg = matches[0]
    changed = msg.data["text"].upper()
    assert changed != msg.data["text"]
    ask = scripted(read=[{"ref": msg.ref, "hands_over": True, "quote": changed}])
    assert not agent.read_messages(Brain([ask]), f)

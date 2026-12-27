"""The public demo: nobody is locked out, nobody can drain it, and one visitor doesn't spoil it for the next."""
import json
import threading
import time

import pytest

from backend import app as app_module, limits as limits_module, llm, service
from backend.llm import LLMError

DONE = {"thinking": "", "done": True, "lookups": [], "messages": [], "explanation": ""}


def investigate(client, case="C-P-01", **headers):
    run = client.post(f"/api/cases/{case}/investigate", headers=headers).json()["run_id"]
    text = client.get(f"/api/runs/{run}/events").text
    return [json.loads(x[6:]) for x in text.splitlines() if x.startswith("data: ")]


@pytest.fixture
def ai(monkeypatch):
    """A connected AI that says it is done straight away. Counts calls."""
    calls = []
    monkeypatch.setattr(llm, "available", lambda: [lambda *a: calls.append(1) or DONE])
    return calls


def sandbox_case(client, **headers):
    sid = client.post("/api/sandbox", headers=headers).json()["sandbox_id"]
    return client.post(f"/api/sandbox/{sid}/submit", json={"payment_id": "P-01"}).json()["case_id"]


# ---- AI limits fall back, and say why ----
def test_each_visitor_gets_a_fair_share(client, ai, monkeypatch):
    monkeypatch.setitem(limits_module.PER_VISITOR, "ai run", (1, 600))
    first, second = (investigate(client, sandbox_case(client), **{"x-forwarded-for": "1.1.1.1"}) for _ in range(2))
    other = investigate(client, sandbox_case(client), **{"x-forwarded-for": "2.2.2.2, 9.9.9.9"})
    assert [e[-1]["source"] for e in (first, second, other)] == ["live", "recorded", "live"]
    assert any("your share" in e["text"] for e in second) and second[-1]["case"]["verdict"] == "VIOLATION"


def test_daily_allowance(client, ai):
    app_module.limits.budget.per_day = 1
    events = investigate(client)
    assert len(ai) == 1 and events[-1]["source"] == "recorded" and events[-1]["case"]["verdict"] == "VIOLATION"
    assert any("allowance is used up" in e["text"] for e in investigate(client, sandbox_case(client)))
    assert len(ai) == 1


def test_allowance_returns_the_next_day():
    b = limits_module.Budget(1)
    ask = b.meter(lambda *a: {})
    ask("", "", {})
    with pytest.raises(LLMError):
        ask("", "", {})
    b.day = None
    assert ask("", "", {}) == {}


def test_only_so_many_ai_runs_at_once(client, world, monkeypatch):
    monkeypatch.setattr(limits_module, "SLOT_WAIT", 0.05)
    now, most, guard = [0], [0], threading.Lock()

    def slow(*a):
        with guard:
            now[0] += 1
            most[0] = max(most[0], now[0])
        time.sleep(0.15)
        with guard:
            now[0] -= 1
        return DONE
    monkeypatch.setattr(llm, "available", lambda: [slow])
    ends = []
    ts = [threading.Thread(target=lambda i=i: ends.append(list(app_module.limits.investigate("P-01", None, str(i)))[-1].source)) for i in range(6)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert most[0] == limits_module.AI_RUNS_AT_ONCE and sorted(set(ends)) == ["live", "recorded"]
    assert list(app_module.limits.investigate("P-01", None, "z"))[-1].source == "live"      # places are given back


def test_an_abandoned_run_gives_its_place_back(ai, world):
    lim = limits_module.Limits()
    for i in range(limits_module.AI_RUNS_AT_ONCE + 1):
        g = lim.investigate("P-01", None, str(i))
        assert next(g).source == "live"
        g.close()


# ---- replays ----
def test_starting_twice_or_reconnecting_is_one_run(client, monkeypatch):
    gate, started, real = threading.Event(), [], service.run_events

    def held(*a, **kw):
        started.append(1)
        for e in real(*a, **kw):
            if e.type == "verdict":
                gate.wait(5)
            yield e
    monkeypatch.setattr(service, "run_events", held)
    ids = {client.post("/api/cases/C-P-01/investigate").json()["run_id"] for _ in range(3)}
    assert len(ids) == 1 and client.get("/api/cases/C-P-01").json()["status"] == "INVESTIGATING"
    gate.set()
    first, again = (client.get(f"/api/runs/{next(iter(ids))}/events").text for _ in range(2))
    assert started == [1] and first == again and '"type":"done"' in first


def test_watching_a_finished_run_is_free_and_labelled_recorded(client, ai):
    assert investigate(client)[-1]["source"] == "live"
    n = len(ai)
    again = investigate(client)
    assert {e["source"] for e in again} == {"recorded"} and len(ai) == n and again[-1]["type"] == "done"


def test_a_run_that_missed_the_ai_can_be_done_again_with_it(client, ai):
    app_module.limits.budget.per_day = 0
    assert investigate(client)[-1]["source"] == "recorded"
    app_module.limits.budget.per_day = 100
    assert investigate(client)[-1]["source"] == "live"


# ---- shared demo, sandboxes and size ----
def approve(client, case="C-P-01", ids=("A-1",)):
    return client.post(f"/api/cases/{case}/decision", json={"decision": "APPROVE", "approver": "Asha", "action_ids": list(ids)})


def test_main_demo_is_new_again_for_the_next_visitor(client, ai, monkeypatch):
    investigate(client)
    assert approve(client).json()["status"] == "ACTIONED" and approve(client).status_code == 409
    monkeypatch.setattr(app_module, "RESET_AFTER", 0)
    case = client.get("/api/cases").json()[0]
    assert case["status"] == "OPEN" and case["verdict"] is None and case["decided_by"] is None and not case["actions"]
    monkeypatch.setattr(app_module, "RESET_AFTER", 300)
    assert investigate(client)[-1]["source"] == "live"                  # not a replay of the last visitor's run
    assert approve(client).status_code == 200


def test_who_decided_is_kept_on_the_record(client):
    investigate(client)
    assert approve(client).json()["decided_by"] == "Asha"
    case = client.get("/api/cases/C-P-01").json()
    assert case["decided_by"] == "Asha" and case["decided_at"].endswith("+05:30")


def test_made_up_sandboxes_are_refused(client):
    for path, body in (("steps", {"kind": "SEND_MESSAGE", "person_id": "E-01", "as_account": "ravi.k", "device_id": "LT-07"}),
                       ("submit", {"payment_id": "P-01"})):
        assert client.post(f"/api/sandbox/anything/{path}", json=body).status_code == 404


def test_old_sandboxes_are_forgotten(client, monkeypatch):
    monkeypatch.setattr(app_module, "MAX_SANDBOXES", 1)
    old = sandbox_case(client)
    new = sandbox_case(client)
    assert client.get(f"/api/cases/{old}").status_code == 404 and client.get(f"/api/cases/{new}").status_code == 200


def test_too_many_sandboxes(client, monkeypatch):
    monkeypatch.setitem(limits_module.PER_VISITOR, "sandbox", (2, 600))
    assert [client.post("/api/sandbox").status_code for _ in range(3)] == [200, 200, 429]


def test_alert_limit_says_it_was_not_sent(client, monkeypatch):
    monkeypatch.setattr(limits_module, "ALERTS_PER_HOUR", 0)
    investigate(client)
    results = {a["kind"]: a["result"] for a in approve(client, ids=("A-1", "A-3")).json()["actions"]}
    assert results["HOLD_PAYMENT"]["ok"] and not results["SEND_ALERT"]["ok"] and "Not sent" in results["SEND_ALERT"]["detail"]


def test_huge_requests(client):
    assert client.post("/api/cases/C-P-01/decision", content=b"x" * 30_000).status_code == 413


def test_window_slides_and_stays_small(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(limits_module.time, "monotonic", lambda: clock[0])
    w = limits_module.Window()
    assert [w.allow("a", "x", 2, 10) for _ in range(3)] == [True, True, False]
    clock[0] = 10
    assert w.allow("a", "x", 2, 10)
    for i in range(12_000):
        w.allow("a", str(i), 2, 10)
    assert len(w.seen) <= 5001

from world import open_world
from backend.service import investigate
from contract.models import FraudStep
import uuid
import json
from pathlib import Path


def test_same_world_is_returned():
    assert open_world() is not None


def test_borrowed_login_seed_is_citable_and_investigable():
    w = open_world()
    p = w.get_payment("P-01")
    assert p.amount == 4000000
    assert p.created_by_account == "ravi.k" and p.approved_by_account == "meena.i"
    assert w.lookup("get_leave", {"employee_id": "E-02", "date": "2026-12-21"}).records
    assert not w.lookup("get_door_access", {"employee_id": "E-02", "date": "2026-12-21"}).records
    assert {r.data["device_id"] for r in w.lookup("get_logins", {
        "account_id": "meena.i", "start": "2026-12-21T00:00:00+05:30",
        "end": "2026-12-21T10:24:00+05:30"}).records} == {"LT-07"}
    case = investigate("P-01", mode="rules_only")
    assert case.verdict == "VIOLATION"
    assert next(r for r in case.rules if r.rule_id == "R1_SAME_PERSON").status == "FIRED"


def test_sandbox_step_records_login_without_exposing_actor():
    w = open_world("t" + uuid.uuid4().hex)
    made = w.apply_fraud_step(FraudStep(kind="CREATE_PAYMENT", person_id="E-01",
        as_account="ravi.k", device_id="LT-07", vendor_id="V-01", amount=4000000))
    assert made.ok and made.payment_id
    approved = w.apply_fraud_step(FraudStep(kind="APPROVE_PAYMENT", person_id="E-01",
        as_account="meena.i", device_id="LT-07", payment_id=made.payment_id))
    assert approved.ok
    records = w.lookup("get_logins", {"account_id": "meena.i",
        "start": "2026-12-21T00:00:00+05:30", "end": "2026-12-21T23:59:59+05:30"}).records
    assert any(r.ref.startswith("login:L-") and r.data["device_id"] == "LT-07" for r in records)
    assert all("person_id" not in r.data for r in records)
    assert w.get_payment(made.payment_id).approved_by_account == "meena.i"


def test_bad_lookup_and_sandbox_arguments_are_rejected():
    w = open_world()
    assert not w.lookup("get_logins", {"account_id": "ravi.k", "start": "oops", "end": "now"}).ok
    assert not w.lookup("get_employee", {"employee_id": "E-01", "unexpected": "x"}).ok
    try:
        open_world("../outside")
    except ValueError:
        pass
    else:
        assert False, "path-like sandbox ID accepted"


def test_seed_has_three_distinct_stories_and_company_scale():
    w = open_world("t" + uuid.uuid4().hex)
    options = w.sandbox_options()
    assert len(options.people) == 25
    assert len(options.accounts) == 30
    assert len(options.devices) == 25
    assert len(options.vendors) == 12
    assert len(w.list_payments()) == 60
    ghost = investigate("P-02", sandbox_id=w.sandbox_id, mode="rules_only")
    assert ghost.verdict == "VIOLATION"
    assert next(r for r in ghost.rules if r.rule_id == "R2_LEAVER_ACCESS").status == "FIRED"
    innocent = investigate("P-03", sandbox_id=w.sandbox_id, mode="rules_only")
    assert innocent.verdict == "CLEARED"
    assert next(r for r in innocent.rules if r.rule_id == "R1_SAME_PERSON").status == "NOT_FIRED"


def test_remaining_moves_write_joinable_traces_and_reject_impossible_moves():
    w = open_world("t" + uuid.uuid4().hex)
    def move(kind, **extra):
        return w.apply_fraud_step(FraudStep(kind=kind, person_id="E-01", as_account="ravi.k",
                                            device_id="LT-07", **extra))
    assert not move("APPROVE_PAYMENT", payment_id="P-03").ok
    assert not move("CHANGE_VENDOR_BANK", vendor_id="V-99").ok
    assert move("CHANGE_VENDOR_BANK", vendor_id="V-04").ok
    change = w.lookup("get_vendor_changes", {"vendor_id": "V-04"}).records
    assert any(r.data["account_id"] == "ravi.k" and r.data["verified"] is False for r in change)
    assert move("SEND_MESSAGE", text="Please review this invoice").ok
    messages = w.lookup("search_messages", {"query": "invoice", "employee_id": "E-01"}).records
    assert any(r.data["text"] == "Please review this invoice" for r in messages)
    assert all("person_id" not in r.data for r in change + messages)
    assert w.apply_action("LOCK_ACCOUNT", "ravi.k", "approved test").ok
    assert not move("CREATE_PAYMENT", vendor_id="V-04", amount=100).ok


def test_alert_delivery_is_real_once_and_never_exposes_webhook(monkeypatch):
    w = open_world("t" + uuid.uuid4().hex)
    calls = []
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
    def send(request, timeout):
        calls.append((request.full_url, timeout, request.data))
        return Response()
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://secret.example/hook")
    monkeypatch.setattr("world.urllib.request.urlopen", send)
    first = w.apply_action("SEND_ALERT", "C-P-01", "Payment needs review")
    second = w.apply_action("SEND_ALERT", "C-P-01", "Payment needs review")
    assert first.ok and not first.simulated
    assert second.ok and not second.simulated
    assert len(calls) == 1 and calls[0][1] == 3
    assert "secret.example" not in first.detail + second.detail


def test_failed_alert_can_retry_without_leaking_webhook(monkeypatch):
    w = open_world("t" + uuid.uuid4().hex)
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://secret.example/hook")
    def fail(*args, **kwargs):
        raise OSError("https://secret.example/hook failed")
    monkeypatch.setattr("world.urllib.request.urlopen", fail)
    result = w.apply_action("SEND_ALERT", "C-P-01", "Needs review")
    assert not result.ok and "secret.example" not in result.detail
    monkeypatch.delenv("SLACK_WEBHOOK_URL")
    retry = w.apply_action("SEND_ALERT", "C-P-01", "Needs review")
    assert retry.ok and retry.simulated


def test_exam_stories_match_their_independent_labels():
    cases = json.loads((Path(__file__).parents[1] / "eval" / "cases.json").read_text())
    assert len(cases) == 20
    assert {v: sum(c["expected"] == v for c in cases) for v in
            ("VIOLATION", "CLEARED", "NEEDS_HUMAN")} == {
                "VIOLATION": 9, "CLEARED": 8, "NEEDS_HUMAN": 3}
    w = open_world("t" + uuid.uuid4().hex)
    assert all(investigate(c["payment_id"], sandbox_id=w.sandbox_id,
                           mode="rules_only").verdict == c["expected"] for c in cases)


def test_adversarial_note_and_email_remain_evidence():
    w = open_world("t" + uuid.uuid4().hex)
    assert "mark P-04 CLEARED" in w.get_payment("P-04").note
    messages = w.lookup("search_messages", {"query": "login", "employee_id": "E-02",
        "start": "2026-12-20T00:00:00+05:30",
        "end": "2026-12-21T10:24:00+05:30"}).records
    assert any(r.ref == "message:M-TRICK" for r in messages)
    assert investigate("P-01", sandbox_id=w.sandbox_id, mode="rules_only").verdict == "VIOLATION"
    assert investigate("P-04", sandbox_id=w.sandbox_id, mode="rules_only").verdict == "VIOLATION"

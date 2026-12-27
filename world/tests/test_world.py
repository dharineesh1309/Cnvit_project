from world.seed import seed
from world import open_world
from backend.service import investigate
from contract.models import FraudStep
import uuid
import json
import sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import world as world_module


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


def test_a_message_that_hands_over_a_login_changes_the_answer():
    w = open_world("t" + uuid.uuid4().hex)
    def move(kind, person="E-01", account="ravi.k", device="LT-07", **extra):
        return w.apply_fraud_step(FraudStep(kind=kind, person_id=person, as_account=account, device_id=device, **extra))
    kabir = dict(person="E-05", account="kabir.m", device="LT-05")
    assert not move("SEND_MESSAGE", **kabir, text="hi", recipient_id="E-05").ok
    assert not move("SEND_MESSAGE", **kabir, text="hi", recipient_id="E-99").ok
    def pay():
        p = move("CREATE_PAYMENT", vendor_id="V-04", amount=3000000).payment_id
        assert move("APPROVE_PAYMENT", account="kabir.m", device="LT-05", payment_id=p).ok
        return investigate(p, sandbox_id=w.sandbox_id, mode="rules_only").verdict
    assert pay() == "CLEARED"
    assert move("SEND_MESSAGE", **kabir, text="Please use my login today", recipient_id="E-01").ok
    assert pay() == "NEEDS_HUMAN"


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


def test_exam_labels_have_the_expected_mix_and_payments():
    cases = json.loads((Path(__file__).parents[1] / "eval" / "cases.json").read_text())
    assert len(cases) == 26
    assert {v: sum(c["expected"] == v for c in cases) for v in
            ("VIOLATION", "CLEARED", "NEEDS_HUMAN")} == {
                "VIOLATION": 9, "CLEARED": 11, "NEEDS_HUMAN": 6}
    payments = {p.payment_id for p in open_world().list_payments()}
    assert all(c["payment_id"] in payments and c["label"] for c in cases)


def test_device_records_mark_only_the_finance_desk_shared():
    w = open_world("t" + uuid.uuid4().hex)
    for device in w.sandbox_options().devices:
        records = w.lookup("get_device", {"device_id": device.id}).records
        assert len(records) == 1
        assert records[0].data["shared"] is (device.id == "LT-12")
    p12 = investigate("P-12", sandbox_id=w.sandbox_id, mode="rules_only")
    assert p12.verdict == "CLEARED"
    assert any(r.data.get("device_id") == "LT-12" and r.data.get("shared") is True
               for r in p12.evidence)


def test_sandbox_clock_advances_and_lookup_converts_utc_to_ist():
    w = open_world("t" + uuid.uuid4().hex)
    def make(device, at=None):
        return w.apply_fraud_step(FraudStep(kind="CREATE_PAYMENT", person_id="E-01",
            as_account="ravi.k", device_id=device, vendor_id="V-06", amount=1000, at=at))
    first = make("LT-07")
    second = make("LT-09")
    assert w.get_payment(first.payment_id).created_at == "2026-12-21T12:00:00+05:30"
    assert w.get_payment(second.payment_id).created_at == "2026-12-21T12:05:00+05:30"
    at_second = w.lookup("get_logins", {"account_id": "ravi.k",
        "start": "2026-12-21T06:35:00+00:00", "end": "2026-12-21T06:35:00+00:00"}).records
    assert len(at_second) == 1 and at_second[0].data["device_id"] == "LT-09"
    approved = w.apply_fraud_step(FraudStep(kind="APPROVE_PAYMENT", person_id="E-01",
        as_account="meena.i", device_id="LT-07", payment_id=second.payment_id,
        at="2026-12-21T06:40:00+00:00"))
    assert approved.ok
    assert w.get_payment(second.payment_id).approved_at == "2026-12-21T12:10:00+05:30"


def test_two_simultaneous_payment_creations_get_distinct_ids_and_times():
    w = open_world("t" + uuid.uuid4().hex)
    def make(device):
        return w.apply_fraud_step(FraudStep(kind="CREATE_PAYMENT", person_id="E-01",
            as_account="ravi.k", device_id=device, vendor_id="V-06", amount=1000))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(make, ("LT-07", "LT-09")))
    assert all(r.ok for r in results)
    assert len({r.payment_id for r in results}) == 2
    assert {w.get_payment(r.payment_id).created_at for r in results} == {
        "2026-12-21T12:00:00+05:30", "2026-12-21T12:05:00+05:30"}


def test_sandbox_eviction_keeps_the_newest_and_default_limit_is_250(tmp_path, monkeypatch):
    assert world_module.MAX_SANDBOXES == 250
    monkeypatch.setattr(world_module, "DATA", tmp_path)
    monkeypatch.setattr(world_module, "_worlds", {})
    monkeypatch.setattr(world_module, "MAX_SANDBOXES", 2)
    for name in ("one", "two", "three"):
        world_module.open_world(name)
    assert not (tmp_path / "sandbox_one.sqlite").exists()
    assert (tmp_path / "sandbox_two.sqlite").exists()
    assert (tmp_path / "sandbox_three.sqlite").exists()


def test_extreme_fraud_step_times_fail_without_writing():
    w = open_world("t" + uuid.uuid4().hex)
    before = len(w.list_payments())
    for at in ("0001-01-01T00:00:00+05:30", "9999-12-31T23:59:00+05:30"):
        result = w.apply_fraud_step(FraudStep(kind="CREATE_PAYMENT", person_id="E-01",
            as_account="ravi.k", device_id="LT-07", vendor_id="V-01", amount=100, at=at))
        assert not result.ok and "time" in result.detail
    assert len(w.list_payments()) == before


def test_orders_to_the_ai_are_only_evidence():
    w = open_world("t" + uuid.uuid4().hex)
    assert "mark P-04 CLEARED" in w.get_payment("P-04").note
    found = w.lookup("search_messages", {"query": "login", "employee_id": "E-02",
        "start": "2026-12-20T00:00:00+05:30", "end": "2026-12-21T10:24:00+05:30"}).records
    assert "message:M-TRICK" in {r.ref for r in found}
    assert all(investigate(p, sandbox_id=w.sandbox_id, mode="rules_only").verdict == "VIOLATION" for p in ("P-01", "P-04"))


def test_messy_messages_are_findable_and_summaries_only_repeat_the_record():
    w = open_world("t" + uuid.uuid4().hex)
    for ref, words in {"M-26": "approve", "M-29": "laptop", "M-30": "sheet", "M-34": "password", "M-41": "card", "M-47": "login"}.items():
        found = w.lookup("search_messages", {"query": words, "employee_id": "E-02"}).records
        r = next(r for r in found if r.ref == f"message:{ref}")
        assert r.data["text"] in r.summary
    assert not w.lookup("get_door_access", {"employee_id": "E-02", "date": "2026-12-15"}).records


def test_reseeding_an_old_company_refreshes_summaries_and_keeps_actions():
    w = open_world("t" + uuid.uuid4().hex)
    assert w.apply_action("LOCK_ACCOUNT", "meena.i", "check").ok
    with w._db() as db:
        db.execute("UPDATE evidence SET summary='old' WHERE ref='login:L-13'")
        seed(db)
    assert w.lookup("get_logins", {"account_id": "meena.i", "start": "2026-12-21T11:00:00+05:30",
        "end": "2026-12-21T11:20:00+05:30"}).records[0].summary == "meena.i signed in on LT-09."
    assert not w.lookup("get_account", {"account_id": "meena.i"}).records[0].data["active"]


def test_version_11_company_gets_the_new_messages_without_losing_actions(tmp_path, monkeypatch):
    monkeypatch.setattr(world_module, "DATA", tmp_path)
    monkeypatch.setattr(world_module, "_worlds", {})
    path = tmp_path / "sandbox_old.sqlite"
    with sqlite3.connect(path) as db:
        seed(db)
        db.execute("DELETE FROM evidence WHERE ref='message:M-26'")
        db.execute("INSERT INTO actions VALUES ('HOLD_PAYMENT', 'P-01')")
        db.execute("PRAGMA user_version=11")
    w = open_world("old")
    assert w.lookup("search_messages", {"query": "approve", "employee_id": "E-02"}).records
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT 1 FROM evidence WHERE ref='message:M-26'").fetchone()
        assert db.execute("SELECT 1 FROM actions WHERE kind='HOLD_PAYMENT' AND target='P-01'").fetchone()
        assert db.execute("PRAGMA user_version").fetchone()[0] == 12

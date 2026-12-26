from world import open_world
from backend.service import investigate
from contract.models import FraudStep
import uuid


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
        "end": "2026-12-21T23:59:59+05:30"}).records} == {"LT-07"}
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

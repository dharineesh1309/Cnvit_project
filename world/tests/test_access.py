import json
import sqlite3
import uuid

from contract.models import FraudStep
import world
from world.seed import seed


def _new_world():
    return world.open_world("risk" + uuid.uuid4().hex)


def test_seeded_risks_have_citable_evidence_and_used_is_record_based():
    risks = _new_world().access_risks()
    by_kind = {kind: [r for r in risks if r.kind == kind] for kind in
               ("CAN_DO_BOTH", "LEAVER_ACTIVE", "SHARED_LOGIN")}
    assert {r.person_id for r in by_kind["CAN_DO_BOTH"]} >= {"E-03", "E-06", "E-08", "E-10"}
    assert {r.person_id for r in by_kind["LEAVER_ACTIVE"]} >= {"E-03", "E-25"}
    assert {r.person_id for r in by_kind["SHARED_LOGIN"]} >= {"E-02", "E-17", "E-21"}
    assert all(r.records and all(record.ref and record.system and record.summary for record in r.records)
               for r in risks)
    assert all("person_id" not in record.data for r in risks for record in r.records)
    assert len({r.risk_id for r in risks}) == len(risks)
    assert [(r.kind, r.person_id, r.risk_id) for r in risks] == sorted(
        (r.kind, r.person_id, r.risk_id) for r in risks)
    both = {r.person_id: r for r in by_kind["CAN_DO_BOTH"]}
    assert both["E-06"].accounts == ["staff06", "staff06.backup"]
    assert not both["E-06"].used and not both["E-10"].used
    assert both["E-08"].used and "payment:P-06" in {e.ref for e in both["E-08"].records}
    assert "expired temporary handover" in both["E-10"].summary
    assert all(r.used for r in by_kind["LEAVER_ACTIVE"] + by_kind["SHARED_LOGIN"])


def test_shared_login_requires_corroboration_and_lookalikes_stay_clear():
    risks = _new_world().access_risks()
    ids = {(r.kind, r.person_id) for r in risks}
    assert ("CAN_DO_BOTH", "E-12") not in ids  # revoked handover
    assert ("CAN_DO_BOTH", "E-24") not in ids  # inactive account with both rights
    assert ("LEAVER_ACTIVE", "E-24") not in ids  # left, but account is locked
    assert all(("SHARED_LOGIN", person) not in ids for person in ("E-04", "E-05", "E-14"))
    shared = {r.person_id: r for r in risks if r.kind == "SHARED_LOGIN"}
    assert {"login:AR-17", "leave:AR-17", "device:LT-18"} <= {e.ref for e in shared["E-17"].records}
    assert {"login:AR-21A", "login:AR-21B"} <= {e.ref for e in shared["E-21"].records}
    assert "device:LT-12" not in {e.ref for r in shared.values() for e in r.records}


def test_rights_are_combined_across_accounts_and_scan_uses_all_rows():
    w = _new_world()
    assert any(r.kind == "CAN_DO_BOTH" and r.person_id == "E-06" for r in w.access_risks())
    with w._db() as db:
        row = db.execute("SELECT data FROM evidence WHERE ref='account:staff06.backup'").fetchone()
        data = json.loads(row[0])
        data["rights"].remove("APPROVE_PAYMENT")
        db.execute("UPDATE evidence SET data=? WHERE ref='account:staff06.backup'", (json.dumps(data),))
    assert not any(r.kind == "CAN_DO_BOTH" and r.person_id == "E-06" for r in w.access_risks())
    # More than 20 login records exist, but the scanner still finds the late records.
    assert any(r.kind == "SHARED_LOGIN" and r.person_id == "E-21" for r in w.access_risks())


def test_supplier_change_and_approval_through_two_accounts_marks_used():
    w = _new_world()
    def move(kind, account, person, **extra):
        return w.apply_fraud_step(FraudStep(kind=kind, person_id=person, as_account=account,
                                            device_id="LT-06", **extra))
    made = move("CREATE_PAYMENT", "ravi.k", "E-01", vendor_id="V-02", amount=1000)
    assert made.ok
    assert move("CHANGE_VENDOR_BANK", "staff06", "E-06", vendor_id="V-02").ok
    assert move("APPROVE_PAYMENT", "staff06.backup", "E-06", payment_id=made.payment_id).ok
    risk = next(r for r in w.access_risks() if r.kind == "CAN_DO_BOTH" and r.person_id == "E-06")
    assert risk.used
    assert f"payment:{made.payment_id}" in {record.ref for record in risk.records}
    assert any(record.ref.startswith("vendor_change:") for record in risk.records)


def test_version_12_database_upgrades_to_access_examples_without_losing_actions(tmp_path, monkeypatch):
    monkeypatch.setattr(world, "DATA", tmp_path)
    monkeypatch.setattr(world, "_worlds", {})
    path = tmp_path / "sandbox_old.sqlite"
    with sqlite3.connect(path) as db:
        seed(db)
        db.execute("DELETE FROM evidence WHERE ref='login:AR-21B'")
        db.execute("INSERT INTO actions VALUES ('HOLD_PAYMENT', 'P-01')")
        db.execute("PRAGMA user_version=12")
    w = world.open_world("old")
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 13
        assert db.execute("SELECT 1 FROM actions WHERE kind='HOLD_PAYMENT' AND target='P-01'").fetchone()
    assert any(r.kind == "SHARED_LOGIN" and r.person_id == "E-21" for r in w.access_risks())


def test_an_approved_fix_closes_the_spot_in_a_fresh_scan_and_stores_nothing():
    w = _new_world()
    before = w.access_risks()
    assert all(r.fix for r in before)
    for risk in before:
        assert risk.risk_id not in {r.risk_id for r in w.access_risks({risk.risk_id})}, risk.risk_id
    # switching off the leaver's login also ends their power to do both; taking approval off does not switch it off
    assert "can-do-both:E-03" not in {r.risk_id for r in w.access_risks({"leaver-active:E-03"})}
    assert "leaver-active:E-03" in {r.risk_id for r in w.access_risks({"can-do-both:E-03"})}
    assert w.access_risks({r.risk_id for r in before}) == []
    assert w.access_risks({"no-such-risk"}) == before == w.access_risks()

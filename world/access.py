"""Find access weaknesses from recorded company facts, without an LLM."""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta

from contract.models import AccessRisk, EvidenceRecord, Payment


def _records(db: sqlite3.Connection, tool: str) -> list[EvidenceRecord]:
    return [EvidenceRecord(ref=row["ref"], system=row["system"], summary=row["summary"],
                           data=json.loads(row["data"])) for row in db.execute(
        "SELECT ref, system, summary, data FROM evidence WHERE tool=? ORDER BY ref", (tool,))]


def _payment_record(payment: Payment) -> EvidenceRecord:
    approver = payment.approved_by_account or "no account"
    return EvidenceRecord(ref=f"payment:{payment.payment_id}", system="PAYMENTS",
                          summary=f"{payment.payment_id} was created by {payment.created_by_account} and approved by {approver}.",
                          data=payment.model_dump())


def _unique(records: list[EvidenceRecord]) -> list[EvidenceRecord]:
    return list({record.ref: record for record in records}.values())


def _when(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def close(db: sqlite3.Connection, risk: AccessRisk) -> None:
    """Make the change a person approved. The caller scans again and then rolls it back."""
    for account_id in risk.accounts:
        row = db.execute("SELECT data FROM evidence WHERE tool='get_account' AND account_id=?", (account_id,)).fetchone()
        data = json.loads(row[0])
        if risk.kind == "LEAVER_ACTIVE":
            data["active"] = False
        elif risk.kind == "CAN_DO_BOTH":
            data["rights"] = [r for r in data.get("rights", []) if r != "APPROVE_PAYMENT"]
        db.execute("UPDATE evidence SET data=? WHERE tool='get_account' AND account_id=?", (json.dumps(data), account_id))


def scan(db: sqlite3.Connection) -> list[AccessRisk]:
    """Use all stored records; lookup()'s 20-row display limit must not hide a risk."""
    employees = {r.data["employee_id"]: r for r in _records(db, "get_employee")}
    accounts = _records(db, "get_account")
    devices = {r.data["device_id"]: r for r in _records(db, "get_device")}
    logins = _records(db, "get_logins")
    leaves = _records(db, "get_leave")
    doors = _records(db, "get_door_access")
    changes = _records(db, "get_vendor_changes")
    payments = [Payment.model_validate(dict(row)) for row in db.execute("SELECT * FROM payments")]
    account_by_id = {r.data["account_id"]: r for r in accounts}
    accounts_by_person: dict[str, list[EvidenceRecord]] = defaultdict(list)
    logins_by_account: dict[str, list[EvidenceRecord]] = defaultdict(list)
    doors_by_person_date: dict[tuple[str, date], list[EvidenceRecord]] = defaultdict(list)
    leaves_by_person: dict[str, list[EvidenceRecord]] = defaultdict(list)
    for record in accounts:
        accounts_by_person[record.data["employee_id"]].append(record)
    for record in logins:
        logins_by_account[record.data["account_id"]].append(record)
    for record in doors:
        at = _when(record.data.get("at"))
        if at and record.data.get("direction") == "IN":
            doors_by_person_date[(record.data["employee_id"], at.date())].append(record)
    for record in leaves:
        leaves_by_person[record.data["employee_id"]].append(record)
    now = datetime.fromisoformat(db.execute("SELECT at FROM sandbox_clock WHERE id=1").fetchone()[0])
    risks: list[AccessRisk] = []

    # Rights belong to a person across every active account, including an unrevoked
    # temporary handover that remains in the account's actual rights list.
    for person_id, owned in sorted(accounts_by_person.items()):
        employee = employees.get(person_id)
        if employee is None:
            continue
        active = [r for r in owned if r.data.get("active") is True]
        maker = [r for r in active if {"CREATE_PAYMENT", "EDIT_VENDOR"} & set(r.data.get("rights", []))]
        approver = [r for r in active if "APPROVE_PAYMENT" in r.data.get("rights", [])]
        if maker and approver:
            ids = {r.data["account_id"] for r in active}
            maker_ids = {r.data["account_id"] for r in maker}
            approver_ids = {r.data["account_id"] for r in approver}
            used_payments = [p for p in payments if p.created_by_account in maker_ids
                             and p.approved_by_account in approver_ids]
            used_changes = [(c, p) for c in changes for p in payments
                            if c.data.get("account_id") in maker_ids
                            and p.approved_by_account in approver_ids
                            and c.data.get("vendor_id") == p.vendor_id
                            and (changed := _when(c.data.get("at"))) is not None
                            and (approved := _when(p.approved_at)) is not None
                            and changed <= approved]
            used_records = [_payment_record(p) for p in used_payments]
            used_records += [record for change, payment in used_changes
                             for record in (change, _payment_record(payment))]
            overdue = [r for r in active if (h := r.data.get("handover"))
                       and not h.get("revoked") and h.get("right") in r.data.get("rights", [])
                       and (ends := _when(h.get("ends_at"))) and ends < now]
            detail = " An expired temporary handover still grants approval." if overdue else ""
            risks.append(AccessRisk(
                risk_id=f"can-do-both:{person_id}", kind="CAN_DO_BOTH", person_id=person_id,
                person_name=employee.data["name"],
                summary=f"{employee.data['name']} has maker or supplier-change and approval rights across active accounts.{detail}",
                accounts=sorted(ids), used=bool(used_records),
                fix=f"Take the right to approve payments off {' and '.join(sorted(approver_ids))}.",
                records=_unique([employee, *maker, *approver, *used_records])))

        exit_text = employee.data.get("exit_date")
        try:
            exit_date = date.fromisoformat(exit_text) if exit_text else None
        except ValueError:
            exit_date = None
        if exit_date is not None and exit_date < now.date():
            left_active = [r for r in active]
            if left_active:
                ids = {r.data["account_id"] for r in left_active}
                post_logins = [r for account in ids for r in logins_by_account[account]
                               if (at := _when(r.data.get("at"))) and at.date() > exit_date]
                post_payments = [p for p in payments if
                                 (p.created_by_account in ids and (at := _when(p.created_at)) and at.date() > exit_date)
                                 or (p.approved_by_account in ids and (at := _when(p.approved_at)) and at.date() > exit_date)]
                observed = [*post_logins, *(_payment_record(p) for p in post_payments)]
                risks.append(AccessRisk(
                    risk_id=f"leaver-active:{person_id}", kind="LEAVER_ACTIVE", person_id=person_id,
                    person_name=employee.data["name"],
                    summary=f"{employee.data['name']} left on {exit_date}, but an account remains active.",
                    accounts=sorted(ids), used=bool(observed),
                    fix=f"Switch off {' and '.join(sorted(ids))}.",
                    records=_unique([employee, *left_active, *observed])))

    # A foreign personal laptop alone is not proof. Require corroboration:
    # the account owner was on leave and the laptop owner entered the office,
    # or the account signed in from different places at impossible speed.
    for account_id, sessions in sorted(logins_by_account.items()):
        account = account_by_id.get(account_id)
        if account is None:
            continue
        owner = account.data["employee_id"]
        employee = employees.get(owner)
        if employee is None:
            continue
        suspicious: list[EvidenceRecord] = []
        for session in sessions:
            at = _when(session.data.get("at"))
            device = devices.get(session.data.get("device_id"))
            if at is None or device is None or device.data.get("shared"):
                continue
            device_owner = device.data.get("employee_id")
            if device_owner != owner:
                for leave in leaves_by_person[owner]:
                    if leave.data.get("start", "9999") <= at.date().isoformat() <= leave.data.get("end", "0001"):
                        entries = [r for r in doors_by_person_date[(device_owner, at.date())]
                                   if (entered := _when(r.data.get("at"))) and entered <= at]
                        if entries and device_owner in employees:
                            suspicious.extend([session, device, leave, entries[0], employees[device_owner]])
            place = session.data.get("place")
            if place:
                for other in sessions:
                    other_at = _when(other.data.get("at"))
                    other_device = devices.get(other.data.get("device_id"))
                    if (other is not session and other_at and other_device
                            and other.data.get("place") and other.data["place"] != place
                            and other_device.ref != device.ref
                            and abs(other_at - at) <= timedelta(minutes=30)):
                        suspicious.extend([session, device, other, other_device])
        if suspicious:
            risks.append(AccessRisk(
                risk_id=f"shared-login:{account_id}", kind="SHARED_LOGIN", person_id=owner,
                person_name=employee.data["name"],
                summary=f"{account_id} has sessions that need review across people, devices or places.",
                accounts=[account_id], used=True,
                fix=f"Reset the password on {account_id} and sign it out everywhere.",
                records=_unique([employee, account, *suspicious])))
    return sorted(risks, key=lambda risk: (risk.kind, risk.person_id, risk.risk_id))

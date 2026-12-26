"""Deterministic first slice of the synthetic company."""
import json
import sqlite3

DAY = "2026-12-21"


def seed(db: sqlite3.Connection) -> None:
    db.executescript("""
        CREATE TABLE payments (
          payment_id TEXT PRIMARY KEY, vendor_id TEXT NOT NULL, vendor_name TEXT NOT NULL,
          amount INTEGER NOT NULL, created_by_account TEXT NOT NULL, created_at TEXT NOT NULL,
          approved_by_account TEXT, approved_at TEXT, note TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL DEFAULT 'APPROVED');
        CREATE TABLE evidence (
          ref TEXT PRIMARY KEY, tool TEXT NOT NULL, system TEXT NOT NULL, summary TEXT NOT NULL,
          data TEXT NOT NULL, employee_id TEXT, account_id TEXT, device_id TEXT,
          vendor_id TEXT, at TEXT, start TEXT, end TEXT);
        CREATE INDEX evidence_lookup ON evidence(tool, employee_id, account_id, device_id, vendor_id, at);
        CREATE TABLE actions (kind TEXT NOT NULL, target TEXT NOT NULL, PRIMARY KEY(kind, target));
    """)
    db.execute("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?,?,?)", (
        "P-01", "V-01", "Shakti Traders", 4000000, "ravi.k", f"{DAY}T10:12:00+05:30",
        "meena.i", f"{DAY}T10:24:00+05:30", "Urgent year-end invoice", "APPROVED"))

    def add(tool, ref, system, summary, **data):
        db.execute("INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
            ref, tool, system, summary, json.dumps(data, sort_keys=True),
            data.get("employee_id"), data.get("account_id"), data.get("device_id"),
            data.get("vendor_id"), data.get("at"), data.get("start"), data.get("end")))

    add("get_employee", "employee:E-01", "HR", "Ravi Kumar is an accounts executive.",
        employee_id="E-01", name="Ravi Kumar", role="Accounts Executive", exit_date=None)
    add("get_employee", "employee:E-02", "HR", "Meena Iyer is the finance manager.",
        employee_id="E-02", name="Meena Iyer", role="Finance Manager", exit_date=None)
    add("get_leave", "leave:LV-01", "HR", "Meena Iyer was on approved leave 20-24 Dec 2026.",
        employee_id="E-02", start="2026-12-20", end="2026-12-24")
    add("get_account", "account:ravi.k", "LOGIN", "ravi.k belongs to Ravi Kumar.",
        account_id="ravi.k", employee_id="E-01", active=True, rights=["CREATE_PAYMENT", "EDIT_VENDOR"])
    add("get_account", "account:meena.i", "LOGIN", "meena.i belongs to Meena Iyer.",
        account_id="meena.i", employee_id="E-02", active=True, rights=["APPROVE_PAYMENT"])
    add("get_logins", "login:L-01", "LOGIN", "ravi.k logged in from LT-07 at 10:02.",
        account_id="ravi.k", device_id="LT-07", at=f"{DAY}T10:02:00+05:30")
    add("get_logins", "login:L-02", "LOGIN", "meena.i logged in from LT-07 at 10:21.",
        account_id="meena.i", device_id="LT-07", at=f"{DAY}T10:21:00+05:30")
    add("get_device", "device:LT-07", "LOGIN", "Laptop LT-07 is assigned to Ravi Kumar.",
        device_id="LT-07", employee_id="E-01", recent_accounts=["ravi.k", "meena.i"])
    add("get_device", "device:LT-09", "LOGIN", "Laptop LT-09 is assigned to Meena Iyer.",
        device_id="LT-09", employee_id="E-02", recent_accounts=[])
    add("get_door_access", "door:DR-01", "DOOR", "Ravi Kumar entered at 09:41.",
        employee_id="E-01", direction="IN", at=f"{DAY}T09:41:00+05:30")
    add("get_vendor_changes", "vendor_change:VC-01", "ERP", "ravi.k changed Shakti Traders' bank details.",
        vendor_id="V-01", account_id="ravi.k", field="bank_account", verified=False,
        at=f"{DAY}T10:05:00+05:30")
    add("get_approval_policy", "policy:AP-01", "ERP", "Above INR 25,00,000 needs a finance manager.",
        limit=2500000, role="Finance Manager")
    add("search_messages", "message:M-01", "MESSAGES", "Meena told Ravi he could use her login.",
        sender_id="E-02", recipient_id="E-01", text="I am travelling, use my login if anything is urgent.",
        at="2026-12-20T17:00:00+05:30")
    db.commit()

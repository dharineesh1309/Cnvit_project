"""SQLite-backed synthetic company. Public interface: contract.world_api.World."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import urllib.request
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from contract.models import (AccessRisk, ActionResult, EvidenceRecord, FraudStep, Option,
                             Payment, SandboxOptions, StepResult, ToolResult)
from contract.world_api import TOOLS
from world.access import close, scan as scan_access_risks
from world.seed import seed

DATA = Path(__file__).parent / "_data"
SANDBOX_ID = re.compile(r"[A-Za-z0-9_-]{1,48}\Z")
IST = timezone(timedelta(hours=5, minutes=30))
MAX_SANDBOXES = 250
_worlds: dict[str | None, "SqliteWorld"] = {}
_open_lock = threading.RLock()
_active: dict[Path, int] = {}


def open_world(sandbox_id: str | None = None) -> "SqliteWorld":
    if sandbox_id is not None and not SANDBOX_ID.fullmatch(sandbox_id):
        raise ValueError("sandbox_id must be 1-48 letters, digits, underscores or hyphens")
    with _open_lock:
        return _open_world_locked(sandbox_id)


def _open_world_locked(sandbox_id: str | None) -> "SqliteWorld":
    if sandbox_id in _worlds:
        return _worlds[sandbox_id]
    DATA.mkdir(exist_ok=True)
    path = DATA / ("main.sqlite" if sandbox_id is None else f"sandbox_{sandbox_id}.sqlite")
    created = not path.exists()
    if created:
        with closing(sqlite3.connect(path)) as db:
            with db:
                seed(db)
    else:
        with closing(sqlite3.connect(path)) as db:
            with db:
                if db.execute("PRAGMA user_version").fetchone()[0] < 13:
                    seed(db)
    if created and sandbox_id is not None:
        sandboxes = sorted(DATA.glob("sandbox_*.sqlite"), key=lambda p: p.stat().st_mtime)
        excess = max(0, len(sandboxes) - MAX_SANDBOXES)
        idle = [p for p in sandboxes if p != path and not _active.get(p)]
        if len(idle) < excess:
            path.unlink()
            raise RuntimeError("All sandbox slots are busy")
        for old in idle[:excess]:
            old.unlink()
            _worlds.pop(old.stem.removeprefix("sandbox_"), None)
    world = SqliteWorld(path, sandbox_id)
    _worlds[sandbox_id] = world
    if sum(key is not None for key in _worlds) > MAX_SANDBOXES:
        for key in list(_worlds):
            if key is not None and key != sandbox_id:
                del _worlds[key]
                break
    return world


class SqliteWorld:
    def __init__(self, path: Path, sandbox_id: str | None):
        self.path, self.sandbox_id = path, sandbox_id

    @contextmanager
    def _db(self):
        with _open_lock:
            if not self.path.exists():
                raise RuntimeError("Sandbox has expired")
            db = sqlite3.connect(self.path, timeout=5)
            _active[self.path] = _active.get(self.path, 0) + 1
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()
            with _open_lock:
                _active[self.path] -= 1
                if not _active[self.path]:
                    del _active[self.path]

    def list_payments(self) -> list[Payment]:
        with self._db() as db:
            return [Payment.model_validate(dict(r)) for r in db.execute("SELECT * FROM payments ORDER BY payment_id")]

    def get_payment(self, payment_id: str) -> Payment | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM payments WHERE payment_id=?", (payment_id,)).fetchone()
        return Payment.model_validate(dict(row)) if row else None

    def lookup(self, tool: str, args: dict[str, Any]) -> ToolResult:
        if tool not in TOOLS:
            return ToolResult(ok=False, tool=tool, error=f"Unknown tool; use one of {', '.join(TOOLS)}")
        if not isinstance(args, dict):
            return ToolResult(ok=False, tool=tool, error="Arguments must be an object")
        _, required, optional = TOOLS[tool]
        missing, extra = set(required) - set(args), set(args) - set(required) - set(optional)
        if missing or extra:
            return ToolResult(ok=False, tool=tool, error=f"Missing {sorted(missing)}; unknown {sorted(extra)}")
        if any(not isinstance(v, str) or not v.strip() or len(v) > 200 for v in args.values()):
            return ToolResult(ok=False, tool=tool, error="Arguments must be nonempty strings of at most 200 characters")
        args = dict(args)
        for name in ("date", "start", "end"):
            if name in args:
                try:
                    t = datetime.fromisoformat(args[name])
                    if name != "date" and t.tzinfo is None:
                        raise ValueError
                    if name == "date" and (len(args[name]) != 10 or "T" in args[name]):
                        raise ValueError
                    if name != "date":
                        args[name] = t.astimezone(IST).isoformat()
                except (ValueError, OverflowError):
                    return ToolResult(ok=False, tool=tool, error=f"{name} must be an ISO {'date' if name == 'date' else 'time with offset'}")
        if "start" in args and "end" in args and args["start"] > args["end"]:
            return ToolResult(ok=False, tool=tool, error="start must be no later than end")
        conditions, params = ["tool=?"], [tool]
        for key in ("employee_id", "account_id", "device_id", "vendor_id"):
            if key in args and tool != "search_messages":
                conditions.append(f"{key}=?")
                params.append(args[key])
        if tool == "get_leave":
            conditions.extend(("start<=?", "end>=?"))
            params.extend((args["date"], args["date"]))
        elif tool == "get_door_access":
            conditions.append("substr(at,1,10)=?")
            params.append(args["date"])
        elif tool == "get_logins":
            conditions.append("at>=? AND at<=?")
            params.extend((args["start"], args["end"]))
        elif tool == "search_messages":
            words = re.findall(r"\w+", args["query"].casefold())[:10]
            if not words:
                return ToolResult(ok=False, tool=tool, error="query needs at least one word")
            conditions.append("(" + " OR ".join("lower(json_extract(data, '$.text')) LIKE ?" for _ in words) + ")")
            params.extend(f"%{word}%" for word in words)
            if "employee_id" in args:
                conditions.append("(json_extract(data, '$.sender_id')=? OR json_extract(data, '$.recipient_id')=?)")
                params.extend((args["employee_id"], args["employee_id"]))
            if "start" in args:
                conditions.append("at>=?")
                params.append(args["start"])
            if "end" in args:
                conditions.append("at<=?")
                params.append(args["end"])
        sql = "SELECT ref, system, summary, data FROM evidence WHERE " + " AND ".join(conditions) + " ORDER BY at DESC, ref LIMIT 21"
        with self._db() as db:
            rows = db.execute(sql, params).fetchall()
        if len(rows) > 20:
            return ToolResult(ok=False, tool=tool, error="Too many results; narrow the lookup by time or query")
        return ToolResult(ok=True, tool=tool, records=[EvidenceRecord(ref=r["ref"], system=r["system"],
                          summary=r["summary"], data=json.loads(r["data"])) for r in rows])

    def apply_action(self, kind: str, target: str, reason: str) -> ActionResult:
        if kind not in ("HOLD_PAYMENT", "LOCK_ACCOUNT", "SEND_ALERT"):
            return ActionResult(ok=False, kind="SEND_ALERT", target=target, detail="Unknown action")
        if kind == "SEND_ALERT":
            return self._send_alert(target, reason)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            existed = db.execute("SELECT 1 FROM actions WHERE kind=? AND target=?", (kind, target)).fetchone()
            if existed:
                delivery = db.execute("SELECT sent FROM alert_delivery WHERE target=?", (target,)).fetchone()
                return ActionResult(ok=True, kind=kind, target=target, detail="Already recorded",
                                    simulated=not bool(delivery and delivery[0]))
            if kind == "HOLD_PAYMENT":
                if not self.get_payment(target):
                    return ActionResult(ok=False, kind=kind, target=target, detail="Payment not found")
                db.execute("UPDATE payments SET status='HELD' WHERE payment_id=?", (target,))
            elif kind == "LOCK_ACCOUNT":
                row = db.execute("SELECT data FROM evidence WHERE tool='get_account' AND account_id=?", (target,)).fetchone()
                if not row:
                    return ActionResult(ok=False, kind=kind, target=target, detail="Account not found")
                data = json.loads(row[0])
                data["active"] = False
                db.execute("UPDATE evidence SET data=? WHERE tool='get_account' AND account_id=?", (json.dumps(data), target))
            db.execute("INSERT OR IGNORE INTO actions VALUES (?,?)", (kind, target))
        return ActionResult(ok=True, kind=kind, target=target,
                            detail="Alert sent" if kind == "SEND_ALERT" and url else "Action recorded (simulated)",
                            simulated=not (kind == "SEND_ALERT" and bool(url)))

    def _send_alert(self, target: str, reason: str) -> ActionResult:
        # Reserve delivery in a short transaction. Network I/O must not hold the write lock.
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT sent FROM alert_delivery WHERE target=?", (target,)).fetchone()
            if row:
                if row[0] == -1:
                    return ActionResult(ok=False, kind="SEND_ALERT", target=target,
                                        detail="Alert delivery is in progress or needs review")
                return ActionResult(ok=True, kind="SEND_ALERT", target=target,
                                    detail="Already recorded", simulated=not bool(row[0]))
            db.execute("INSERT INTO alert_delivery VALUES (?, -1)", (target,))
        url = os.environ.get("SLACK_WEBHOOK_URL")
        try:
            if url:
                payload = json.dumps({"text": f"TwoKeys: case {target} needs review. {reason}"}).encode("utf-8")
                request = urllib.request.Request(url, data=payload,
                                                 headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(request, timeout=3) as response:
                    if response.status >= 300:
                        raise OSError("delivery failed")
        except Exception:
            with self._db() as db:
                db.execute("DELETE FROM alert_delivery WHERE target=? AND sent=-1", (target,))
            return ActionResult(ok=False, kind="SEND_ALERT", target=target,
                                detail="Alert delivery failed; please retry")
        with self._db() as db:
            db.execute("UPDATE alert_delivery SET sent=? WHERE target=?", (int(bool(url)), target))
            db.execute("INSERT OR IGNORE INTO actions VALUES ('SEND_ALERT', ?)", (target,))
        return ActionResult(ok=True, kind="SEND_ALERT", target=target,
                            detail="Alert sent" if url else "Action recorded (simulated)", simulated=not bool(url))

    def sandbox_options(self) -> SandboxOptions:
        with self._db() as db:
            rows = db.execute("SELECT tool, data FROM evidence WHERE tool IN ('get_employee','get_account','get_device')").fetchall()
        people, accounts, devices = [], [], []
        for row in rows:
            d = json.loads(row["data"])
            if row["tool"] == "get_employee":
                people.append(Option(id=d["employee_id"], label=d["name"]))
            elif row["tool"] == "get_account":
                accounts.append(Option(id=d["account_id"], label=d["account_id"], owner_id=d["employee_id"]))
            else:
                devices.append(Option(id=d["device_id"], label=d["device_id"], owner_id=d["employee_id"]))
        with self._db() as db:
            vendors = db.execute("SELECT DISTINCT vendor_id, vendor_name FROM payments ORDER BY vendor_id").fetchall()
        return SandboxOptions(sandbox_id=self.sandbox_id or "main", people=sorted(people, key=lambda x:x.id),
                              accounts=sorted(accounts, key=lambda x:x.id), devices=sorted(devices, key=lambda x:x.id),
                              vendors=[Option(id=v["vendor_id"], label=v["vendor_name"]) for v in vendors])

    def apply_fraud_step(self, step: FraudStep) -> StepResult:
        if self.sandbox_id is None:
            return StepResult(ok=False, detail="Fraud steps require a private sandbox")
        requested_at = None
        try:
            if step.at is not None:
                requested_at = datetime.fromisoformat(step.at)
                if requested_at.tzinfo is None:
                    raise ValueError
                if requested_at.year in (1, 9999):
                    return StepResult(ok=False, detail="at is outside the supported time range")
                requested_at = requested_at.astimezone(IST)
        except (ValueError, OverflowError):
            return StepResult(ok=False, detail="at must be an ISO time with offset")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            clock = datetime.fromisoformat(db.execute(
                "SELECT at FROM sandbox_clock WHERE id=1").fetchone()[0]).astimezone(IST)
            at_time = requested_at or clock
            try:
                next_clock = max(clock, at_time) + timedelta(minutes=5)
            except OverflowError:
                return StepResult(ok=False, detail="at is outside the supported time range")
            at = at_time.isoformat()
            account = db.execute("SELECT data FROM evidence WHERE tool='get_account' AND account_id=?",
                                 (step.as_account,)).fetchone()
            device = db.execute("SELECT 1 FROM evidence WHERE tool='get_device' AND device_id=?",
                                (step.device_id,)).fetchone()
            person = db.execute("SELECT 1 FROM evidence WHERE tool='get_employee' AND employee_id=?",
                                (step.person_id,)).fetchone()
            if not account or not device or not person:
                return StepResult(ok=False, detail="Unknown account, device or person")
            rights = json.loads(account[0])
            if not rights["active"]:
                return StepResult(ok=False, detail="The account is locked")
            required = {"CREATE_PAYMENT": "CREATE_PAYMENT", "APPROVE_PAYMENT": "APPROVE_PAYMENT",
                        "CHANGE_VENDOR_BANK": "EDIT_VENDOR"}.get(step.kind)
            if required and required not in rights["rights"]:
                return StepResult(ok=False, detail=f"{step.as_account} lacks {required} right")
            if step.kind == "CREATE_PAYMENT":
                vendor = db.execute("SELECT vendor_name FROM payments WHERE vendor_id=? LIMIT 1",
                                    (step.vendor_id,)).fetchone()
                if not vendor or not isinstance(step.amount, int) or step.amount <= 0 or step.amount > 2**63 - 1:
                    return StepResult(ok=False, detail="Choose a known vendor and a positive whole-rupee amount")
                next_id = db.execute("SELECT MAX(CAST(substr(payment_id,3) AS INTEGER)) FROM payments").fetchone()[0] + 1
                payment_id = f"P-{next_id:02d}"
                db.execute("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?,?,?)", (
                    payment_id, step.vendor_id, vendor[0], step.amount, step.as_account, at,
                    None, None, "", "PENDING"))
            elif step.kind == "APPROVE_PAYMENT":
                payment_id = step.payment_id
                payment = db.execute("SELECT * FROM payments WHERE payment_id=?", (payment_id,)).fetchone()
                if not payment or payment["status"] != "PENDING":
                    return StepResult(ok=False, detail="Payment does not exist or is no longer pending")
                if at_time < datetime.fromisoformat(payment["created_at"]).astimezone(IST):
                    return StepResult(ok=False, detail="Approval cannot predate creation")
                db.execute("UPDATE payments SET approved_by_account=?, approved_at=?, status='APPROVED' WHERE payment_id=?",
                           (step.as_account, at, payment_id))
            elif step.kind == "CHANGE_VENDOR_BANK":
                if not db.execute("SELECT 1 FROM payments WHERE vendor_id=?", (step.vendor_id,)).fetchone():
                    return StepResult(ok=False, detail="Unknown vendor")
                number = db.execute("SELECT COALESCE(MAX(CAST(substr(ref,18) AS INTEGER)),0)+1 "
                                    "FROM evidence WHERE tool='get_vendor_changes'").fetchone()[0]
                ref = f"vendor_change:VC-{number:04d}"
                data = dict(vendor_id=step.vendor_id, account_id=step.as_account,
                            field="bank_account", verified=False, at=at)
                db.execute("INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
                    ref, "get_vendor_changes", "ERP",
                    f"{step.as_account} changed the supplier's bank details at {at_time:%H:%M}.",
                    json.dumps(data), None, step.as_account, None, step.vendor_id, at, None, None))
                payment_id = None
            else:
                if not step.text or not step.text.strip() or len(step.text) > 1000:
                    return StepResult(ok=False, detail="Message text must be 1-1000 characters")
                names = {r[0]: r[1] for r in db.execute(
                    "SELECT employee_id, json_extract(data, '$.name') FROM evidence WHERE tool='get_employee'")}
                sender = rights["employee_id"]
                if step.recipient_id is not None and (step.recipient_id not in names or step.recipient_id == sender):
                    return StepResult(ok=False, detail="Choose a colleague to send the message to")
                to = f" to {names[step.recipient_id]}" if step.recipient_id else ""
                number = db.execute("SELECT COALESCE(MAX(CAST(substr(ref,11) AS INTEGER)),0)+1 "
                                    "FROM evidence WHERE tool='search_messages'").fetchone()[0]
                ref = f"message:M-{number:04d}"
                data = dict(sender_id=sender, recipient_id=step.recipient_id, text=step.text, at=at)
                db.execute("INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
                    ref, "search_messages", "MESSAGES", f'{names[sender]}{to}: "{step.text}"',
                    json.dumps(data), None, step.as_account, None, None, at, None, None))
                payment_id = None
            next_login = db.execute("SELECT COALESCE(MAX(CAST(substr(ref,9) AS INTEGER)),0)+1 "
                                    "FROM evidence WHERE tool='get_logins'").fetchone()[0]
            ref = f"login:L-{next_login:04d}"
            data = dict(account_id=step.as_account, device_id=step.device_id, at=at)
            db.execute("INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
                ref, "get_logins", "LOGIN", f"{step.as_account} signed in on {step.device_id} at {at_time:%H:%M}.",
                json.dumps(data), None, step.as_account, step.device_id, None, at, None, None))
            device_row = db.execute("SELECT data FROM evidence WHERE tool='get_device' AND device_id=?",
                                    (step.device_id,)).fetchone()
            device_data = json.loads(device_row[0])
            device_data["recent_accounts"] = list(dict.fromkeys(
                [*device_data["recent_accounts"], step.as_account]))
            db.execute("UPDATE evidence SET data=? WHERE tool='get_device' AND device_id=?",
                       (json.dumps(device_data), step.device_id))
            db.execute("UPDATE sandbox_clock SET at=? WHERE id=1",
                       (next_clock.isoformat(),))
        return StepResult(ok=True, detail=f"{step.kind} recorded", payment_id=payment_id)

    def access_risks(self, fixed=()) -> list[AccessRisk]:
        with self._db() as db:
            risks = scan_access_risks(db)
            if not fixed:
                return risks
            for risk in risks:
                if risk.risk_id in fixed:
                    close(db, risk)
            # old sign-ins stay on record after a password reset, so approval closes a shared login, not the scan
            left = [r for r in scan_access_risks(db) if not (r.kind == "SHARED_LOGIN" and r.risk_id in fixed)]
            db.rollback()                         # a what-if: the shared company and its cases stay as they were
            return left

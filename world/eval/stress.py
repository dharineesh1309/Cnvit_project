"""Offline, reproducible scale check. Run: python -m world.eval.stress.

The generated database lives in a temporary directory, never in the demo's
world/_data. Fraud labels exist only in this process, outside lookup records.
"""
from __future__ import annotations

import json
import random
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import quantiles
from unittest.mock import patch

from backend.service import investigate
from world import SqliteWorld
from world.seed import seed as seed_schema

HERE = Path(__file__).parent
IST = timezone(timedelta(hours=5, minutes=30))
EMPLOYEES = 500
PAYMENTS = 20_000
FRAUD_EVERY = 200
DAYS = 42


def generate(path: Path, seed_number: int = 27) -> dict[str, str]:
    """Return hidden labels by payment ID; none are stored in the company DB."""
    import world
    target = path.resolve()
    if target == world.DATA.resolve() or world.DATA.resolve() in target.parents:
        raise ValueError("Stress data must stay outside the deployed demo database")
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed_number)
    hidden: dict[str, str] = {}
    with sqlite3.connect(path) as db:
        seed_schema(db)  # the production schema; discard its small demo records
        db.execute("DELETE FROM payments")
        db.execute("DELETE FROM evidence")
        db.execute("DELETE FROM actions")
        db.execute("DELETE FROM alert_delivery")
        evidence = []
        payments = []
        device_users = {i: {f"acct{i:04d}"} for i in range(1, EMPLOYEES + 1)}
        doors_seen: set[tuple[int, str]] = set()

        def add(tool, ref, system, summary, **data):
            evidence.append((ref, tool, system, summary, json.dumps(data, sort_keys=True),
                             data.get("employee_id"), data.get("account_id"), data.get("device_id"),
                             data.get("vendor_id"), data.get("at"), data.get("start"), data.get("end")))

        def entry(person: int, day: str) -> None:
            key = (person, day)
            if key in doors_seen:
                return
            doors_seen.add(key)
            add("get_door_access", f"door:ST-{person:04d}-{day}", "DOOR",
                f"E-{person:04d} entered the office.", employee_id=f"E-{person:04d}",
                direction="IN", at=f"{day}T08:00:00+05:30")

        for person in range(1, EMPLOYEES + 1):
            employee_id, account = f"E-{person:04d}", f"acct{person:04d}"
            manager = person >= 451
            leaver = 401 <= person <= 425
            role = "Finance Manager" if manager else "Accounts Executive"
            add("get_employee", f"employee:{employee_id}", "HR", f"{employee_id} is a {role}.",
                employee_id=employee_id, name=f"Synthetic Employee {person}", role=role,
                exit_date="2026-11-09" if leaver else None)
            rights = (["APPROVE_PAYMENT"] if manager else ["CREATE_PAYMENT", "EDIT_VENDOR"])
            if 426 <= person <= 450:
                rights.append("APPROVE_PAYMENT")
            add("get_account", f"account:{account}", "LOGIN", f"{account} belongs to {employee_id}.",
                account_id=account, employee_id=employee_id, active=True, rights=rights)
        add("get_approval_policy", "policy:STRESS", "ERP", "Above INR 25,00,000 needs a finance manager.",
            limit=2_500_000, role="Finance Manager")

        start = datetime(2026, 11, 10, 9, 0, tzinfo=IST)
        for number in range(1, PAYMENTS + 1):
            kind = ("SAME_PERSON", "LEAVER", "JUNIOR", "BANK")[(number // FRAUD_EVERY - 1) % 4] if number % FRAUD_EVERY == 0 else None
            maker = rng.randint(1, 400)
            approver = rng.randint(476, 500)
            vendor = rng.randint(1, 50)
            amount = rng.randint(20_000, 90_000)
            at = start + timedelta(days=(number - 1) % DAYS,
                                   hours=((number - 1) // DAYS) % 8,
                                   minutes=rng.randint(0, 59))
            approved = at + timedelta(minutes=15)
            if kind:
                hidden[f"S-{number:05d}"] = kind
                slot = (number // FRAUD_EVERY - 1) % 25
                if kind == "SAME_PERSON":
                    approver = 451 + slot
                    add("get_leave", f"leave:ST-{number}", "HR", f"E-{approver:04d} was on leave.",
                        employee_id=f"E-{approver:04d}", start=at.date().isoformat(), end=at.date().isoformat())
                    device_users[maker].add(f"acct{approver:04d}")
                elif kind == "LEAVER":
                    maker = 401 + slot
                elif kind == "JUNIOR":
                    approver = 426 + slot
                    amount = 3_200_000
                else:
                    vendor = 51 + slot
                    add("get_vendor_changes", f"vendor_change:ST-{number}", "ERP",
                        f"acct{maker:04d} changed V-{vendor:04d} bank details.",
                        vendor_id=f"V-{vendor:04d}", account_id=f"acct{maker:04d}",
                        field="bank_account", verified=False,
                        at=(at - timedelta(hours=1)).isoformat())
            payment_id = f"S-{number:05d}"
            payments.append((payment_id, f"V-{vendor:04d}", f"Synthetic Supplier {vendor}", amount,
                             f"acct{maker:04d}", at.isoformat(), f"acct{approver:04d}",
                             approved.isoformat(), "Synthetic invoice", "APPROVED"))
            maker_device = f"LT-{maker:04d}"
            approver_device = maker_device if kind == "SAME_PERSON" else f"LT-{approver:04d}"
            for account, device, moment, tag in (
                (maker, maker_device, at - timedelta(minutes=5), "M"),
                (approver, approver_device, approved - timedelta(minutes=5), "A")):
                add("get_logins", f"login:ST-{number}-{tag}", "LOGIN",
                    f"acct{account:04d} signed in on {device}.", account_id=f"acct{account:04d}",
                    device_id=device, at=moment.isoformat())
            if kind != "LEAVER":
                entry(maker, at.date().isoformat())
            if kind != "SAME_PERSON":
                entry(approver, approved.date().isoformat())
        for person, users in device_users.items():
            add("get_device", f"device:LT-{person:04d}", "LOGIN", f"LT-{person:04d} is assigned to E-{person:04d}.",
                device_id=f"LT-{person:04d}", employee_id=f"E-{person:04d}",
                shared=False, recent_accounts=sorted(users))
        for number in range(1, 1001):
            sender, recipient = 1 + number % 400, 1 + (number + 7) % 400
            add("search_messages", f"message:ST-{number:04d}", "MESSAGES",
                f"E-{sender:04d} sent an invoice update to E-{recipient:04d}.",
                sender_id=f"E-{sender:04d}", recipient_id=f"E-{recipient:04d}",
                text="Monthly invoice update", at=(start + timedelta(days=number % DAYS)).isoformat())
        db.executemany("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?,?,?)", payments)
        db.executemany("INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", evidence)
        db.execute("CREATE INDEX IF NOT EXISTS stress_login ON evidence(tool, account_id, at)")
        db.execute("CREATE INDEX IF NOT EXISTS stress_door ON evidence(tool, employee_id, at)")
        db.execute("CREATE INDEX IF NOT EXISTS stress_vendor ON evidence(tool, vendor_id, at)")
    return hidden


def _lookup_times(world: SqliteWorld) -> dict[str, dict[str, float]]:
    probes = {
        "get_employee": {"employee_id": "E-0001"},
        "get_account": {"account_id": "acct0001"},
        "get_device": {"device_id": "LT-0001"},
        "get_logins": {"account_id": "acct0476", "start": "2026-11-10T00:00:00+05:30", "end": "2026-12-21T23:59:59+05:30"},
        "get_leave": {"employee_id": "E-0451", "date": "2026-12-21"},
        "get_door_access": {"employee_id": "E-0001", "date": "2026-12-21"},
        "get_vendor_changes": {"vendor_id": "V-0051"},
        "get_approval_policy": {},
        "search_messages": {"query": "invoice"},
    }
    results = {}
    for tool, args in probes.items():
        durations = []
        for trial in range(31):
            current = dict(args)
            if tool == "get_employee":
                current["employee_id"] = f"E-{1 + (trial * 17) % EMPLOYEES:04d}"
            elif tool == "get_account":
                current["account_id"] = f"acct{1 + (trial * 17) % EMPLOYEES:04d}"
            elif tool == "get_device":
                current["device_id"] = f"LT-{1 + (trial * 17) % EMPLOYEES:04d}"
            elif tool == "get_logins":
                current["account_id"] = f"acct{476 + trial % 25:04d}"
            elif tool == "get_leave":
                current["employee_id"] = f"E-{451 + trial % 25:04d}"
            elif tool == "get_door_access":
                current["employee_id"] = f"E-{476 + trial % 25:04d}"
            elif tool == "get_vendor_changes":
                current["vendor_id"] = f"V-{51 + trial % 25:04d}"
            begin = time.perf_counter()
            result = world.lookup(tool, current)
            elapsed = (time.perf_counter() - begin) * 1000
            if not result.ok:
                raise RuntimeError(f"{tool} failed: {result.error}")
            durations.append(elapsed)
        measured = durations[1:]
        results[tool] = {"max_ms": round(max(measured), 3),
                         "p95_ms": round(quantiles(measured, n=20)[18], 3)}
    return results


def run(seed_number: int = 27, normal_sample: int = 100,
        report_path: Path = HERE / "stress.json") -> dict:
    with tempfile.TemporaryDirectory(prefix="twokeys-stress-") as directory:
        path = Path(directory) / "company.sqlite"
        begin = time.perf_counter()
        hidden = generate(path, seed_number)
        generation_seconds = round(time.perf_counter() - begin, 3)
        world = SqliteWorld(path, "stress")
        lookups = _lookup_times(world)
        ordinary = [f"S-{n:05d}" for n in range(1, PAYMENTS + 1) if f"S-{n:05d}" not in hidden]
        selected = sorted(hidden) + random.Random(seed_number + 1).sample(ordinary, normal_sample)
        counts = {"fraud_violation": 0, "fraud_needs_human": 0, "fraud_cleared": 0,
                  "ordinary_violation": 0, "ordinary_needs_human": 0, "ordinary_cleared": 0}
        review_reasons: dict[str, int] = {}
        begin = time.perf_counter()
        with patch("backend.service.open_world", return_value=world):
            for payment_id in selected:
                case = investigate(payment_id, sandbox_id="stress", mode="rules_only")
                verdict = case.verdict
                group = "fraud" if payment_id in hidden else "ordinary"
                counts[f"{group}_{verdict.lower()}"] += 1
                if group == "ordinary" and verdict == "NEEDS_HUMAN":
                    for rule in case.rules:
                        if rule.status == "UNKNOWN":
                            review_reasons[rule.rule_id] = review_reasons.get(rule.rule_id, 0) + 1
        investigation_seconds = round(time.perf_counter() - begin, 3)
    report = {"generated_at": datetime.now(IST).isoformat(), "seed": seed_number,
              "employees": EMPLOYEES, "payments": PAYMENTS, "period_days": DAYS,
              "hidden_frauds": len(hidden), "lookup_trials_per_tool": 30,
              "rules_only_sample": len(selected), "ordinary_sample": normal_sample,
              "counts": counts, "ordinary_review_reasons": review_reasons, "lookup_ms": lookups,
              "generation_seconds": generation_seconds,
              "investigation_seconds": investigation_seconds,
              "note": "Rules-only counts are from the stated sample, not all 20,000 payments. The stress database was temporary."}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = report_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(report_path)
    return report


def main() -> None:
    report = run()
    print(f"Stress run: {report['employees']} employees, {report['payments']} payments, "
          f"{report['hidden_frauds']} hidden frauds, {report['rules_only_sample']} cases checked")
    print(json.dumps({"counts": report["counts"], "ordinary_review_reasons": report["ordinary_review_reasons"],
                      "lookup_ms": report["lookup_ms"]}, indent=2))


if __name__ == "__main__":
    main()

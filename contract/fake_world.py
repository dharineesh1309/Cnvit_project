"""A tiny stand-in company with one borrowed-login case, so nobody waits for anybody.

Sanjay replaces it by changing world/__init__.py. Do not add features here.
"""
from __future__ import annotations

from contract.models import (AccessRisk, ActionResult, EvidenceRecord, FraudStep, Option, Payment,
                             SandboxOptions, StepResult, ToolResult)
from contract.world_api import TOOLS

D = "2026-12-21"


def _r(ref, system, summary, **data):
    return EvidenceRecord(ref=ref, system=system, summary=summary, data=data)


# (record, ids that find it)
RECORDS = {
    "get_employee": [(_r("employee:E-01", "HR", "Ravi Kumar is an accounts executive.", employee_id="E-01", name="Ravi Kumar", exit_date=None), {"E-01"}),
                     (_r("employee:E-02", "HR", "Meena Iyer is the finance manager.", employee_id="E-02", name="Meena Iyer", exit_date=None), {"E-02"})],
    "get_leave": [(_r("leave:LV-01", "HR", "Meena Iyer was on approved leave 20-24 Dec 2026.", employee_id="E-02", start="2026-12-20", end="2026-12-24"), {"E-02"})],
    "get_account": [(_r("account:ravi.k", "LOGIN", "ravi.k belongs to Ravi Kumar.", account_id="ravi.k", employee_id="E-01", active=True, rights=["CREATE_PAYMENT", "EDIT_VENDOR"]), {"ravi.k"}),
                    (_r("account:meena.i", "LOGIN", "meena.i belongs to Meena Iyer.", account_id="meena.i", employee_id="E-02", active=True, rights=["APPROVE_PAYMENT"]), {"meena.i"})],
    "get_logins": [(_r("login:L-01", "LOGIN", "ravi.k logged in from laptop LT-07 at 10:02.", account_id="ravi.k", device_id="LT-07", at=f"{D}T10:02:00+05:30"), {"ravi.k"}),
                   (_r("login:L-02", "LOGIN", "meena.i logged in from laptop LT-07 at 10:21.", account_id="meena.i", device_id="LT-07", at=f"{D}T10:21:00+05:30"), {"meena.i"})],
    "get_device": [(_r("device:LT-07", "LOGIN", "Laptop LT-07 is assigned to Ravi Kumar.", device_id="LT-07", employee_id="E-01", recent_accounts=["ravi.k", "meena.i"]), {"LT-07"})],
    "get_door_access": [(_r("door:DR-01", "DOOR", "Ravi Kumar entered the office at 09:41.", employee_id="E-01", at=f"{D}T09:41:00+05:30"), {"E-01"})],
    "get_vendor_changes": [(_r("vendor_change:VC-01", "ERP", "ravi.k changed Shakti Traders' bank account at 10:05.", vendor_id="V-01", account_id="ravi.k", field="bank_account", at=f"{D}T10:05:00+05:30"), {"V-01"})],
    "get_approval_policy": [(_r("policy:AP-01", "ERP", "Payments above INR 25,00,000 need a finance manager.", limit=2500000, role="Finance Manager"), set())],
    "search_messages": [(_r("message:M-01", "MESSAGES", "Meena to Ravi: 'I am travelling, use my login if anything is urgent.'", sender_id="E-02", recipient_id="E-01", text="I am travelling, use my login if anything is urgent."), set())],
}


class FakeWorld:
    def __init__(self, sandbox_id: str | None = None):
        self.sandbox_id = sandbox_id
        self.payments = {"P-01": Payment(
            payment_id="P-01", vendor_id="V-01", vendor_name="Shakti Traders", amount=4000000,
            created_by_account="ravi.k", created_at=f"{D}T10:12:00+05:30",
            approved_by_account="meena.i", approved_at=f"{D}T10:24:00+05:30", note="Urgent year-end invoice")}

    def list_payments(self):
        return list(self.payments.values())

    def get_payment(self, payment_id):
        return self.payments.get(payment_id)

    def lookup(self, tool, args):
        if tool not in TOOLS:
            return ToolResult(ok=False, tool=tool, error=f"unknown tool; use one of {', '.join(TOOLS)}")
        _, required, optional = TOOLS[tool]
        missing, extra = set(required) - set(args), set(args) - set(required) - set(optional)
        if missing or extra:
            return ToolResult(ok=False, tool=tool, error=f"missing {sorted(missing)}, unknown {sorted(extra)}")
        values = {str(v) for v in args.values()}
        return ToolResult(ok=True, tool=tool, records=[r for r, keys in RECORDS[tool] if not keys or keys & values])

    def apply_action(self, kind, target, reason):
        if kind == "HOLD_PAYMENT" and target in self.payments:
            self.payments[target].status = "HELD"
        return ActionResult(ok=True, kind=kind, target=target, detail=f"{kind} done on {target} (stand-in)")

    def access_risks(self, fixed=()):
        return [] if "AR-01" in fixed else [AccessRisk(risk_id="AR-01", kind="SHARED_LOGIN", person_id="E-02", person_name="Meena Iyer",
                           summary="Meena's login was used from Ravi's laptop.", accounts=["meena.i"], used=True, fix="Reset the password on meena.i.",
                           records=[RECORDS["get_logins"][1][0], RECORDS["get_device"][0][0]])]

    def sandbox_options(self):
        return SandboxOptions(
            sandbox_id=self.sandbox_id or "main",
            people=[Option(id="E-01", label="Ravi Kumar"), Option(id="E-02", label="Meena Iyer")],
            accounts=[Option(id="ravi.k", label="ravi.k", owner_id="E-01"), Option(id="meena.i", label="meena.i", owner_id="E-02")],
            devices=[Option(id="LT-07", label="Ravi's laptop", owner_id="E-01"), Option(id="LT-09", label="Meena's laptop", owner_id="E-02")],
            vendors=[Option(id="V-01", label="Shakti Traders")])

    def apply_fraud_step(self, step: FraudStep):
        return StepResult(ok=True, detail=f"{step.kind} recorded (stand-in)",
                          payment_id="P-01" if step.kind == "CREATE_PAYMENT" else step.payment_id)

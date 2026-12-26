"""What an investigation knows so far: the payment, every lookup made, and what each one found.

Two ideas matter here:
- "looked and found nothing" is a fact (no door entry), "never looked" is not. Rules must tell them apart.
- A finding of nothing gets its own citable record, so every claim on screen still has a `ref`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from contract.models import EvidenceRecord, Payment, ToolResult

IST = timezone(timedelta(hours=5, minutes=30))
SYSTEM = {"get_employee": "HR", "get_leave": "HR", "get_account": "LOGIN", "get_logins": "LOGIN",
          "get_device": "LOGIN", "get_door_access": "DOOR", "get_vendor_changes": "ERP",
          "get_approval_policy": "ERP", "search_messages": "MESSAGES"}
NOTHING = {"get_employee": "No HR record found for {employee_id}.",
           "get_leave": "No approved leave for {employee_id} on {date}.",
           "get_account": "No account record found for {account_id}.",
           "get_logins": "No login by {account_id} between {start} and {end}.",
           "get_device": "No record of device {device_id}.",
           "get_door_access": "No door entry by {employee_id} on {date}.",
           "get_vendor_changes": "No changes to supplier {vendor_id}.",
           "get_approval_policy": "No approval policy found.",
           "search_messages": "No matching messages found."}


def when(value: Any) -> Optional[datetime]:
    """ISO text -> aware datetime, or None. A time without an offset is read as IST."""
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=IST)


def day(t: datetime) -> str:
    return t.astimezone(IST).date().isoformat()


def payment_record(p: Payment) -> EvidenceRecord:
    approved = f", approved by {p.approved_by_account}" if p.approved_by_account else ", not approved in the system"
    return EvidenceRecord(ref=f"payment:{p.payment_id}", system="PAYMENTS", data=p.model_dump() | {"at": p.approved_at or p.created_at},
                          summary=f"INR {p.amount:,} to {p.vendor_name}: created by {p.created_by_account}{approved}.")


def key(tool: str, args: dict[str, Any]) -> tuple:
    return (tool, *sorted((k, str(v)) for k, v in args.items()))


@dataclass
class Facts:
    payment: Payment
    batch: list[Payment] = field(default_factory=list)                         # same maker, same supplier, close in time
    done: dict[tuple, list[EvidenceRecord]] = field(default_factory=dict)      # successful lookups only
    evidence: dict[str, EvidenceRecord] = field(default_factory=dict)          # ref -> record, in order found
    shared_login: set[str] = field(default_factory=set)                        # messages the LLM read as handing over a login
    _by_tool: dict[str, dict[str, EvidenceRecord]] = field(default_factory=dict)
    _absent: dict[tuple, str] = field(default_factory=dict)

    def __post_init__(self):
        self.payment_ref = f"payment:{self.payment.payment_id}"
        for p in (self.payment, *self.batch):
            r = payment_record(p)
            self.evidence[r.ref] = r

    def add(self, tool: str, args: dict[str, Any], result: ToolResult) -> list[EvidenceRecord]:
        """Store a lookup. Returns the records to show, including a "found nothing" record."""
        if not result.ok:
            return []                                   # a failed lookup is not evidence of anything
        k = key(tool, args)
        self.done[k] = result.records
        for r in result.records:
            self.evidence.setdefault(r.ref, r)
            self._by_tool.setdefault(tool, {}).setdefault(r.ref, r)
        if result.records:
            return result.records
        ref = "none:" + "/".join([tool, *(str(v) for v in args.values())])
        text = NOTHING[tool].format_map({**dict.fromkeys(("employee_id", "account_id", "device_id", "vendor_id",
                                                          "date", "start", "end"), "?"), **args})
        self.evidence[ref] = EvidenceRecord(ref=ref, system=SYSTEM[tool], summary=text, data=dict(args))
        self._absent[k] = ref
        return [self.evidence[ref]]

    # ---- questions the rules ask ----
    def looked(self, tool: str, **args: str) -> bool:
        """Was this looked up? Only the given args have to match."""
        return any(k[0] == tool and all((a, str(v)) in k[1:] for a, v in args.items()) for k in self.done)

    def absent_ref(self, tool: str, **args: str) -> list[str]:
        return [ref for k, ref in self._absent.items()
                if k[0] == tool and all((a, str(v)) in k[1:] for a, v in args.items())]

    def find(self, tool: str, **data: Any) -> list[EvidenceRecord]:
        """Records from a tool whose data matches. Never trusts the query: checks the record itself."""
        return [r for r in self._by_tool.get(tool, {}).values() if all(r.data.get(k) == v for k, v in data.items())]

    def owner(self, account_id: Optional[str]) -> tuple[Optional[str], list[str]]:
        for r in self.find("get_account", account_id=account_id):
            if r.data.get("employee_id"):
                return r.data["employee_id"], [r.ref]
        return None, []

    def employee(self, employee_id: Optional[str]) -> Optional[EvidenceRecord]:
        return next(iter(self.find("get_employee", employee_id=employee_id)), None) if employee_id else None

    def name(self, employee_id: Optional[str]) -> str:
        e = self.employee(employee_id)
        return str((e and e.data.get("name")) or employee_id or "unknown person")

    def sessions(self, account_id: Optional[str], at: Optional[datetime]) -> list[EvidenceRecord]:
        """The account's logins in the 12 hours before an action, latest first."""
        logins = [(when(r.data.get("at")), r) for r in self.find("get_logins", account_id=account_id)] if at else []
        return [r for t, r in sorted((x for x in logins if x[0] and at - timedelta(hours=12) <= x[0] <= at),
                                     key=lambda x: x[0], reverse=True)]

    def session(self, account_id: Optional[str], at: Optional[datetime]) -> Optional[EvidenceRecord]:
        """The login behind an action: the latest one before it."""
        return next(iter(self.sessions(account_id, at)), None)

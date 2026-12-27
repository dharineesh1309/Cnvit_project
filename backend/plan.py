"""The fixed investigation: which lookup comes next, given what is known.

Used by rules_only mode, and when no LLM is available. Stateless: looks at Facts, returns one lookup or None.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any, Iterator, Optional

from backend.facts import Facts, day, key, when

# People rarely write "login" when they hand one over, least of all in Hinglish or Tamil: "mera khula hai, tu hi approve kar dena".
MESSAGE_WORDS = "log pass otp pin id lock account laptop system approv"      # parts of words, so "log" finds "logged in"; at most 10


def _wanted(f: Facts) -> Iterator[tuple[str, dict[str, Any]]]:
    p = f.payment
    made, approved = when(p.created_at), when(p.approved_at)
    for account, at in ((p.created_by_account, made), (p.approved_by_account, approved)):
        if account:
            yield "get_account", {"account_id": account}
            if at:
                yield "get_logins", {"account_id": account, "start": (at - timedelta(hours=12)).isoformat(),
                                     "end": f"{day(at)}T23:59:59+05:30"}
    for account in (p.created_by_account, p.approved_by_account):
        if owner := f.owner(account)[0]:
            yield "get_employee", {"employee_id": owner}
    approver = f.owner(p.approved_by_account)[0]
    if approver and approved:
        for s in f.sessions(p.approved_by_account, approved):       # all of them: the latest may be there to hide another
            if s.data.get("device_id"):
                yield "get_device", {"device_id": s.data["device_id"]}
                for d in f.find("get_device", device_id=s.data["device_id"], shared=False):     # whose laptop is it?
                    if d.data.get("employee_id"):
                        yield "get_employee", {"employee_id": d.data["employee_id"]}
        yield "get_leave", {"employee_id": approver, "date": day(approved)}
        yield "get_door_access", {"employee_id": approver, "date": day(approved)}
        yield "search_messages", {"query": MESSAGE_WORDS, "employee_id": approver,
                                  "start": (approved - timedelta(days=14)).isoformat(), "end": approved.isoformat()}
    yield "get_vendor_changes", {"vendor_id": p.vendor_id}
    yield "get_approval_policy", {}
    # who else touched the supplier
    for r in f.find("get_vendor_changes", vendor_id=p.vendor_id):
        if r.data.get("account_id"):
            yield "get_account", {"account_id": r.data["account_id"]}
            if owner := f.owner(r.data["account_id"])[0]:
                yield "get_employee", {"employee_id": owner}


OPENING = ("get_account", "get_logins", "get_employee")     # who acted, and from where: every case starts here


def next_lookup(f: Facts, failed: set[tuple], only: tuple = ()) -> Optional[tuple[str, dict[str, Any]]]:
    return next(((t, a) for t, a in _wanted(f) if (not only or t in only) and key(t, a) not in f.done and key(t, a) not in failed), None)

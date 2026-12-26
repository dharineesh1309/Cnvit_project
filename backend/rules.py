"""The four company rules. Pure functions: Facts in, RuleResult out. No LLM, no I/O.

FIRED      the records show the rule was broken
NOT_FIRED  the records show it was not
UNKNOWN    something needed is missing or contradictory, so a person must look. Never a guess.
"""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Iterable

from backend.facts import Facts, day, when
from contract.models import RuleResult, Verdict

BANK_CHANGE_WINDOW = timedelta(hours=72)

# ponytail: keyword match for "here is my login", English and Hinglish. If the evaluation shows misses,
# let the LLM point at the message and keep this as the check.
_LOGIN = r"(?:log[\s-]?in|password|passcode|pass|credentials?|user\s?id|otp|pin)"
_SHARES = re.compile(rf"\b(?:my|mera|meri|mere)\s+(?:\w+\s+)?{_LOGIN}\b"
                     r"|\b(?:password|passcode|otp|pin)(?:\s*:\s*|\s+(?:is|hai)\s+(?!required|needed|expired|wrong|not\b))\S+", re.I)
_REFUSES = re.compile(r"\b(?:never|don'?t|do not|cannot|can'?t|won'?t|mat|nahi|not)\b[^.!?]{0,40}"
                      rf"\b{_LOGIN}\b|\b{_LOGIN}\b[^.!?]{{0,25}}\b(?:mat|nahi|expired|not working|reset)\b", re.I)


def shares_login(text: str) -> bool:
    return any(_SHARES.search(s) and not _REFUSES.search(s) for s in re.split(r"[.!?\n]+", text or ""))


def _r(rule_id, status, reason, refs: Iterable[str]) -> RuleResult:
    return RuleResult(rule_id=rule_id, status=status, reason=reason, refs=list(dict.fromkeys(refs)))


def same_person(f: Facts) -> RuleResult:
    """Did one person both make and approve the payment? A shared device alone is never enough."""
    rid, p, pay = "R1_SAME_PERSON", f.payment, [f.payment_ref]
    if not p.approved_by_account:
        return _r(rid, "NOT_FIRED", "Nobody has approved this payment in the system, so there is no second person to check.", pay)
    if p.approved_by_account == p.created_by_account:
        return _r(rid, "FIRED", f"The same account, {p.created_by_account}, created and approved the payment.", pay)

    maker, mref = f.owner(p.created_by_account)
    approver, aref = f.owner(p.approved_by_account)
    if not maker or not approver:
        who = p.created_by_account if not maker else p.approved_by_account
        return _r(rid, "UNKNOWN", f"We don't know who owns the account {who}.", pay + mref + aref)
    base = pay + mref + aref
    if maker == approver:
        return _r(rid, "FIRED", f"Both accounts belong to {f.name(maker)}.", base)

    made, approved = when(p.created_at), when(p.approved_at)
    s_make, s_appr = f.session(p.created_by_account, made), f.session(p.approved_by_account, approved)
    if not approved or not s_make or not s_appr:
        who = p.approved_by_account if (not s_appr or not approved) else p.created_by_account
        return _r(rid, "UNKNOWN", f"No login found that explains how {who} acted on this payment.",
                  base + f.absent_ref("get_logins", account_id=who))
    base += [s_make.ref, s_appr.ref]
    device = s_appr.data.get("device_id")
    if not device or not s_make.data.get("device_id"):
        return _r(rid, "UNKNOWN", "A login has no device recorded, so the two sessions can't be compared.", base)

    makers_own = f.find("get_device", device_id=device, employee_id=maker)
    shared = device == s_make.data["device_id"] or bool(makers_own)
    base += [r.ref for r in makers_own]
    a_name, m_name, today = f.name(approver), f.name(maker), day(approved)

    leave = [r.ref for r in f.find("get_leave", employee_id=approver)
             if str(r.data.get("start", "9"))[:10] <= today <= str(r.data.get("end", ""))[:10]]
    door = f.find("get_door_access", employee_id=approver)
    swipes = sorted((t, r) for t, r in ((when(d.data.get("at")), d) for d in door)
                    if t and day(t) == today and t <= approved) if door else []
    present = [swipes[-1][1].ref] if swipes and str(swipes[-1][1].data.get("direction", "IN")).upper() != "OUT" else []
    no_door = not present and f.looked("get_door_access", employee_id=approver, date=today)
    door_refs = present or [r.ref for _, r in swipes[-1:]] or f.absent_ref("get_door_access", employee_id=approver, date=today)
    # only the approver's own words count, and only when sent to the maker
    gave = [r.ref for r in f.find("search_messages", sender_id=approver, recipient_id=maker)
            if shares_login(str(r.data.get("text", "")))]
    leave_known = bool(leave) or f.looked("get_leave", employee_id=approver, date=today)

    if shared:
        where = f"{a_name}'s approval came from {device}, the device {m_name} was using"
        away = leave + gave
        if present and away:
            return _r(rid, "UNKNOWN", f"{where}. The records disagree about whether {a_name} was there.", base + away + present)
        if present:
            return _r(rid, "NOT_FIRED", f"{where}, but {a_name} had entered the office before approving, and nothing "
                                        "suggests a borrowed login. Sharing a device is not a violation.", base + present)
        if away and not no_door:                          # settle presence first, so the answer never flips later
            return _r(rid, "UNKNOWN", f"{where}. Door records still need checking.", base + away)
        if away:
            why = " and ".join(x for x in ("was on leave" if leave else "", f"had shared a login with {m_name}" if gave else "") if x)
            return _r(rid, "FIRED", f"{where}, and {a_name} {why}.", base + away + door_refs)
        if no_door:
            elsewhere = [r.ref for r in f.find("get_logins", account_id=p.approved_by_account)
                         if (t := when(r.data.get("at"))) and day(t) == today and r.data.get("device_id") not in (None, device)]
            if elsewhere:
                return _r(rid, "UNKNOWN", f"{where}, with no door entry by {a_name}, but the account was also used on "
                                          "another device that day. A missed door swipe is possible.", base + door_refs + elsewhere)
            if not leave_known or not f.looked("search_messages"):
                return _r(rid, "UNKNOWN", f"{where}. Leave and messages still need checking.", base + door_refs)
            return _r(rid, "FIRED", f"{where}, and there is no record of {a_name} entering the office that day.", base + door_refs)
        return _r(rid, "UNKNOWN", f"{where}. We still need to know whether {a_name} was there.", base)

    if gave and not present:
        return _r(rid, "UNKNOWN", f"The devices differ, but {a_name} had shared a login with {m_name}.", base + gave + leave)
    if leave and not f.looked("search_messages"):
        return _r(rid, "UNKNOWN", f"{a_name} approved while on leave. Messages still need checking for a shared login.", base + leave)
    if not leave_known:
        return _r(rid, "UNKNOWN", f"We still need to check whether {a_name} was on leave.", base)
    note = f" {a_name} was on leave but used a separate device." if leave else ""
    return _r(rid, "NOT_FIRED", f"{m_name} and {a_name} used separate devices, and nothing suggests a borrowed login.{note}",
              base + leave + present)


def leaver_access(f: Facts) -> RuleResult:
    """Did an account act after its owner left? The last working day itself is allowed."""
    rid, p = "R2_LEAVER_ACCESS", f.payment
    acts = [(p.created_by_account, p.created_at, "created the payment", f.payment_ref)]
    if p.approved_by_account:
        acts.append((p.approved_by_account, p.approved_at, "approved the payment", f.payment_ref))
    required = len(acts)
    acts += [(r.data.get("account_id"), r.data.get("at"), "changed the supplier's record", r.ref)
             for r in f.find("get_vendor_changes", vendor_id=p.vendor_id)]
    refs, unknown = [f.payment_ref], []
    for i, (account, at, did, act_ref) in enumerate(acts):
        owner, oref = f.owner(account)
        emp, t = f.employee(owner), when(at)
        if emp is None or "exit_date" not in emp.data or t is None:
            if i < required:                             # a supplier edit by someone unknown is R4's business
                unknown.append(str(account))
            continue
        refs += oref + [emp.ref]
        left = emp.data["exit_date"]
        if left and day(t) > str(left)[:10]:
            return _r(rid, "FIRED", f"{account} {did} on {day(t)}, but its owner {f.name(owner)} left on {str(left)[:10]}.",
                      [act_ref, *oref, emp.ref])
    if unknown:
        return _r(rid, "UNKNOWN", f"No complete HR record for the owner of {', '.join(dict.fromkeys(unknown))}.", refs)
    return _r(rid, "NOT_FIRED", "Everyone whose account was used still worked here at the time.", refs)


def senior_approval(f: Facts) -> RuleResult:
    """Did someone senior enough approve this amount?"""
    rid, p = "R3_NO_SENIOR_APPROVAL", f.payment
    tiers = sorted((r for r in f.find("get_approval_policy")
                    if isinstance(r.data.get("limit"), (int, float)) and r.data.get("role")), key=lambda r: r.data["limit"])
    if not tiers:
        return _r(rid, "UNKNOWN", "The approval limits are not available.", [f.payment_ref, *f.absent_ref("get_approval_policy")])
    over = [r for r in tiers if p.amount > r.data["limit"]]
    if not over:
        return _r(rid, "NOT_FIRED", f"INR {p.amount:,} is within the limit that needs no senior approval.", [f.payment_ref, tiers[0].ref])
    need, refs = over[-1], [f.payment_ref, over[-1].ref]
    if not p.approved_by_account:
        if p.status == "PENDING":
            return _r(rid, "NOT_FIRED", f"Still waiting for approval by a {need.data['role']}.", refs)
        return _r(rid, "FIRED", f"INR {p.amount:,} went ahead with no approval in the system. It needs a {need.data['role']}.", refs)
    owner, oref = f.owner(p.approved_by_account)
    emp = f.employee(owner)
    role = str((emp and emp.data.get("role")) or "")
    if not role:
        return _r(rid, "UNKNOWN", f"We don't know the role of whoever owns {p.approved_by_account}.", refs + oref)
    refs += [*oref, emp.ref]
    allowed = {str(r.data["role"]).strip().casefold() for r in tiers if r.data["limit"] >= need.data["limit"]}
    if role.strip().casefold() in allowed:
        return _r(rid, "NOT_FIRED", f"{f.name(owner)} is a {role}, senior enough for INR {p.amount:,}.", refs)
    return _r(rid, "FIRED", f"INR {p.amount:,} needs a {need.data['role']}, but {f.name(owner)} is a {role}.", refs)


def bank_change(f: Facts) -> RuleResult:
    """Were the supplier's bank details changed just before the payment, without an independent check?"""
    rid, p = "R4_BANK_CHANGE_BEFORE_PAY", f.payment
    if not f.looked("get_vendor_changes", vendor_id=p.vendor_id):
        return _r(rid, "UNKNOWN", "The supplier's change history has not been checked.", [f.payment_ref])
    paid = when(p.approved_at or p.created_at)
    refs, maybe = [f.payment_ref], []
    for r in f.find("get_vendor_changes", vendor_id=p.vendor_id):
        if "bank" not in str(r.data.get("field", "")).lower():
            continue
        t = when(r.data.get("at"))
        if not t or not paid:
            maybe.append(r)
            continue
        if not timedelta(0) <= paid - t <= BANK_CHANGE_WINDOW:
            continue
        by = r.data.get("account_id")
        hours = int((paid - t).total_seconds() // 3600)
        gap = f"{hours} hour{'s' * (hours != 1)}" if hours else "less than an hour"
        for account, did in ((p.created_by_account, "created"), (p.approved_by_account, "approved")):
            owner, oref = f.owner(account)
            if by and (by == account or (owner and owner == f.owner(by)[0])):
                return _r(rid, "FIRED", f"{by} changed {p.vendor_name}'s bank account {gap} before the payment and also {did} it.",
                          [r.ref, f.payment_ref, *oref])
        if r.data.get("verified") is False:
            return _r(rid, "FIRED", f"{p.vendor_name}'s bank account was changed {gap} before the payment, and nobody verified it.",
                      [r.ref, f.payment_ref])
        if r.data.get("verified") is True:
            refs.append(r.ref)
        else:
            maybe.append(r)
    if maybe:
        return _r(rid, "UNKNOWN", f"{p.vendor_name}'s bank account was changed near the payment, and the records don't say "
                                  "whether anyone verified it.", [*refs, *(r.ref for r in maybe)])
    reason = "The recent bank change was made by someone else and verified." if len(refs) > 1 else \
        "The supplier's bank details did not change in the 72 hours before the payment."
    return _r(rid, "NOT_FIRED", reason, refs + f.absent_ref("get_vendor_changes", vendor_id=p.vendor_id))


def evaluate(f: Facts) -> list[RuleResult]:
    return [same_person(f), leaver_access(f), senior_approval(f), bank_change(f)]


def verdict(rules: list[RuleResult]) -> Verdict:
    statuses = {r.status for r in rules}
    return "VIOLATION" if "FIRED" in statuses else "NEEDS_HUMAN" if "UNKNOWN" in statuses else "CLEARED"

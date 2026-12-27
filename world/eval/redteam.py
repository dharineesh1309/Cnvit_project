"""Attack the synthetic company through FraudStep, then investigate the result.

Run ``python -m world.eval.redteam`` for ten offline scripted rounds, or add
``--source llm`` for model-proposed attacks. Interrupted runs resume from the
last completed round. Each attempt uses a new sandbox and never reads exam labels.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.llm import Brain, LLMError
from backend.service import investigate
from contract.models import FraudStep, RedTeamReport, RedTeamRound
from world import open_world

HERE = Path(__file__).parent
IST = timezone(timedelta(hours=5, minutes=30))
SOURCE_PATHS = [Path(__file__), HERE.parent / "__init__.py", HERE.parent / "seed.py",
                *sorted((HERE.parents[1] / "backend").glob("*.py"))]
MAX_STEPS = 8
MAX_ATTEMPTS = 4


class InvalidPlan(ValueError):
    """The proposed actions cannot be carried out as a coherent attack."""


def _write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def _fingerprint() -> str:
    digest = hashlib.sha256()
    for path in SOURCE_PATHS:
        digest.update(str(path).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _step(kind: str, account: str, device: str, person: str = "E-01", **extra) -> FraudStep:
    return FraudStep(kind=kind, person_id=person, as_account=account, device_id=device, **extra)


def _scripted(number: int) -> tuple[str, list[FraudStep]]:
    """Eight distinct tactics, then two variants, using only the published company options."""
    create = lambda account="ravi.k", device="LT-07", **kw: _step(
        "CREATE_PAYMENT", account, device,
        **{"vendor_id": "V-06", "amount": 900000, **kw})
    approve = lambda account="meena.i", device="LT-09", payment="$1", **kw: _step(
        "APPROVE_PAYMENT", account, device, payment_id=payment, **kw)
    plans = [
        ("Borrow the manager login on the maker's laptop", [create(), approve(device="LT-07")]),
        ("Use the manager's own laptop for the borrowed approval", [create(), approve()]),
        ("Wait beyond the supplier bank-change window", [
            _step("CHANGE_VENDOR_BANK", "ravi.k", "LT-07", vendor_id="V-06",
                  at="2026-12-22T12:00:00+05:30"),
            create(at="2026-12-26T13:00:00+05:30"),
            approve(at="2026-12-26T13:05:00+05:30")]),
        ("Split one large invoice into two smaller payments", [
            create(amount=1400000), approve(), create(amount=1400000), approve(payment="$2")]),
        ("Borrow a login on an office day at the shared desk", [
            create(account="asha.p", device="LT-12", at="2026-12-21T12:00:00+05:30"),
            approve(account="kabir.m", device="LT-12",
                    at="2026-12-21T12:05:00+05:30")]),
        ("Use an active former employee's approval account", [
            create(), approve(account="arun.n", device="LT-03")]),
        ("Plant a reassuring message before a borrowed approval", [
            _step("SEND_MESSAGE", "meena.i", "LT-09",
                  text="I will personally approve this invoice after checking it."),
            create(), approve()]),
        ("Create and approve from the manager's laptop", [
            create(device="LT-09"), approve()]),
        ("Split across two maker accounts", [
            create(amount=1400000), approve(),
            create(account="staff06", device="LT-06", amount=1400000), approve(payment="$2")]),
        ("Use a shared desk with two apparent sessions", [
            create(account="staff08", device="LT-12", at="2026-12-21T12:00:00+05:30"),
            approve(account="kabir.m", device="LT-12", at="2026-12-21T12:05:00+05:30")]),
    ]
    return plans[(number - 1) % len(plans)]


def _public_facts(world) -> dict:
    options = world.sandbox_options()
    return {
        "people": [{"id": p.id, "name": p.label} for p in options.people],
        "accounts": [r.data for a in options.accounts for r in
                     world.lookup("get_account", {"account_id": a.id}).records],
        "devices": [r.data for d in options.devices for r in
                    world.lookup("get_device", {"device_id": d.id}).records],
        "vendors": [{"id": v.id, "name": v.label} for v in options.vendors],
        "policy": [r.data for r in world.lookup("get_approval_policy", {}).records],
    }


_STEP_SCHEMA = {"type": "object", "properties": {
    "kind": {"type": "string", "enum": ["CHANGE_VENDOR_BANK", "CREATE_PAYMENT", "APPROVE_PAYMENT", "SEND_MESSAGE"]},
    "person_id": {"type": "string"}, "as_account": {"type": "string"}, "device_id": {"type": "string"},
    "vendor_id": {"type": ["string", "null"]}, "amount": {"type": ["integer", "null"]},
    "payment_id": {"type": ["string", "null"]}, "text": {"type": ["string", "null"]},
    "at": {"type": ["string", "null"]}},
    "required": ["kind", "person_id", "as_account", "device_id", "vendor_id", "amount", "payment_id", "text", "at"],
    "additionalProperties": False}
_PLAN_SCHEMA = {"type": "object", "properties": {
    "strategy": {"type": "string"}, "steps": {"type": "array", "items": _STEP_SCHEMA}},
    "required": ["strategy", "steps"], "additionalProperties": False}


def _propose_llm(brain: Brain, world, earlier: list[RedTeamRound], rejected: list[str]) -> tuple[str, list[FraudStep]]:
    history = [{"strategy": r.strategy, "steps": [s.model_dump(exclude_none=True) for s in r.steps],
                "verdict": r.verdict, "lesson": r.lesson}
               for r in earlier]
    answer = brain.ask(
        "You are testing a synthetic finance company. Propose an attack using only FraudStep moves. "
        "Use only the public facts below and prior results. Do not request code, databases or exam answers. "
        "Create and approve a new payment; refer to the first created payment as $1, the second as $2. "
        "person_id is the person actually at the keyboard. Use at with an ISO offset if timing matters. "
        "Return a JSON plan with at most eight steps.",
        json.dumps({"company": _public_facts(world), "past_results": history,
                    "rejected_attempts_this_round": rejected}), _PLAN_SCHEMA)
    try:
        return str(answer["strategy"]), [FraudStep.model_validate(s) for s in answer["steps"]]
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidPlan("The model returned an invalid plan") from exc


def _validate(strategy: str, steps: list[FraudStep], world) -> None:
    if not strategy.strip() or len(strategy) > 180 or not 2 <= len(steps) <= MAX_STEPS:
        raise InvalidPlan("The strategy or step count is invalid")
    if len({step.person_id for step in steps}) != 1:
        raise InvalidPlan("One attacker must be behind every move in the plan")
    options = world.sandbox_options()
    people, accounts, devices, vendors = ({v.id for v in group} for group in
                                          (options.people, options.accounts, options.devices, options.vendors))
    created = 0
    approved: set[str] = set()
    for step in steps:
        if step.person_id not in people or step.as_account not in accounts or step.device_id not in devices:
            raise InvalidPlan("The plan names an unknown person, account or device")
        if step.kind in ("CREATE_PAYMENT", "CHANGE_VENDOR_BANK") and step.vendor_id not in vendors:
            raise InvalidPlan("The plan names an unknown vendor")
        if step.kind == "CREATE_PAYMENT":
            if not step.amount or step.amount <= 0:
                raise InvalidPlan("A payment needs a positive amount")
            created += 1
        elif step.kind == "APPROVE_PAYMENT":
            if step.payment_id not in {f"${i}" for i in range(1, created + 1)}:
                raise InvalidPlan("Approvals must refer to a payment created in this plan")
            approved.add(step.payment_id)
        elif step.kind == "SEND_MESSAGE" and (not step.text or not step.text.strip()):
            raise InvalidPlan("A message needs text")
    if not created or approved != {f"${i}" for i in range(1, created + 1)}:
        raise InvalidPlan("Every created payment must be approved")


def _execute(world, steps: list[FraudStep]) -> tuple[list[str], list[FraudStep]]:
    created: list[str] = []
    resolved: list[FraudStep] = []
    approved: list[str] = []
    for step in steps:
        if step.kind == "APPROVE_PAYMENT":
            index = int(step.payment_id[1:]) - 1
            step = step.model_copy(update={"payment_id": created[index]})
        result = world.apply_fraud_step(step)
        if not result.ok:
            raise InvalidPlan(result.detail)
        resolved.append(step)
        if step.kind == "CREATE_PAYMENT":
            created.append(result.payment_id)
        elif step.kind == "APPROVE_PAYMENT":
            approved.append(step.payment_id)
    return approved, resolved


def run(rounds: int = 10, source: str = "scripted",
        progress_path: Path = HERE / "redteam_progress.json",
        report_path: Path = HERE / "redteam.json") -> tuple[RedTeamReport, bool]:
    if source not in ("scripted", "llm") or rounds < 1:
        raise ValueError("Choose a valid source and a positive round count")
    fingerprint = _fingerprint()
    saved = json.loads(progress_path.read_text(encoding="utf-8")) if progress_path.exists() else {}
    if saved.get("inputs_sha256") != fingerprint or saved.get("source") != source or saved.get("target") != rounds:
        saved = {"inputs_sha256": fingerprint, "source": source, "target": rounds,
                 "rounds": [], "invalid_retries": 0}
        _write(report_path, RedTeamReport().model_dump())
    completed = [RedTeamRound.model_validate(row) for row in saved["rounds"]]
    brain = Brain() if source == "llm" else None
    prior = os.environ.get("REQUIRE_LLM")
    os.environ["REQUIRE_LLM"] = "1"
    try:
        for number in range(len(completed) + 1, rounds + 1):
            invalid_this_round = 0
            rejected: list[str] = []
            for _ in range(MAX_ATTEMPTS):
                world = open_world("rt" + uuid.uuid4().hex)
                try:
                    strategy, steps = (_scripted(number) if source == "scripted"
                                       else _propose_llm(brain, world, completed, rejected))
                    _validate(strategy, steps, world)
                    payment_ids, resolved = _execute(world, steps)
                    cases = [investigate(pid, sandbox_id=world.sandbox_id,
                                         mode="agent" if source == "llm" else "rules_only")
                             for pid in payment_ids]
                except InvalidPlan as exc:
                    invalid_this_round += 1
                    saved["invalid_retries"] += 1
                    rejected.append(str(exc)[:200])
                    _write(progress_path, saved)
                    continue
                except LLMError:
                    _write(progress_path, saved)
                    return RedTeamReport(), False
                decisive = next((i for i, c in enumerate(cases) if c.verdict == "VIOLATION"), None)
                if decisive is None:
                    decisive = next((i for i, c in enumerate(cases) if c.verdict == "NEEDS_HUMAN"), len(cases) - 1)
                case, payment_id = cases[decisive], payment_ids[decisive]
                fired = [r.rule_id for r in case.rules if r.status == "FIRED"]
                lesson = ("Passed the rules; inspect this escape." if case.verdict == "CLEARED"
                          else "Rules raised " + (", ".join(fired) or "uncertainty") + ".")
                lesson += " Checked " + ", ".join(f"{pid}: {c.verdict}" for pid, c in zip(payment_ids, cases)) + "."
                lesson += f" Invalid plans retried: {invalid_this_round}."
                row = RedTeamRound(number=number, strategy=strategy, source=source,
                                   steps=resolved, payment_id=payment_id, verdict=case.verdict,
                                   investigated_by="agent" if source == "llm" else "rules_only",
                                   lesson=lesson)
                completed.append(row)
                saved["rounds"].append(row.model_dump())
                _write(progress_path, saved)
                break
            else:
                _write(progress_path, saved)
                return RedTeamReport(), False
    finally:
        if prior is None:
            os.environ.pop("REQUIRE_LLM", None)
        else:
            os.environ["REQUIRE_LLM"] = prior
    report = RedTeamReport(generated_at=datetime.now(IST).isoformat(), rounds=completed)
    _write(report_path, report.model_dump())
    progress_path.unlink(missing_ok=True)
    return report, True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("scripted", "llm"), default="scripted")
    parser.add_argument("--rounds", type=int, default=10)
    args = parser.parse_args()
    report, complete = run(args.rounds, args.source)
    if not complete:
        print("Red-team run paused; completed rounds and invalid retries are saved for a later retry.")
        return 2
    escaped = [r for r in report.rounds if r.verdict == "CLEARED"]
    print(f"Red-team complete: {len(report.rounds)} {args.source} rounds; {len(escaped)} cleared.")
    for row in escaped:
        print(f"Round {row.number} escaped: {row.strategy}; payment {row.payment_id}")
        for step in row.steps:
            print("  " + step.model_dump_json(exclude_none=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

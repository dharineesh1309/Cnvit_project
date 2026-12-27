"""The shared data format. Every value that crosses a folder boundary is one of these.

Change it only through a shared/ branch (AGENTS.md section 5). Additive, optional fields only.
contract/types.ts mirrors this file; a test fails if they drift apart.

Conventions: money is whole rupees (int). Times are ISO 8601 with +05:30.
Every fact carries a `ref` such as "login:L-0042" so it can be cited and clicked.
A record about a moment puts it in data["at"]; one about a period uses data["start"] and data["end"].
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

RuleId = Literal["R1_SAME_PERSON", "R2_LEAVER_ACCESS", "R3_NO_SENIOR_APPROVAL", "R4_BANK_CHANGE_BEFORE_PAY"]
RuleStatus = Literal["FIRED", "NOT_FIRED", "UNKNOWN"]
Verdict = Literal["VIOLATION", "CLEARED", "NEEDS_HUMAN"]
CaseStatus = Literal["OPEN", "INVESTIGATING", "AWAITING_APPROVAL", "ACTIONED", "CLEARED", "REJECTED"]
ActionKind = Literal["HOLD_PAYMENT", "LOCK_ACCOUNT", "SEND_ALERT"]
System = Literal["HR", "ERP", "PAYMENTS", "LOGIN", "DOOR", "MESSAGES"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- world -> backend -------------------------------------------------------
class Payment(Model):
    payment_id: str
    vendor_id: str
    vendor_name: str
    amount: int
    created_by_account: str
    created_at: str
    approved_by_account: Optional[str] = None
    approved_at: Optional[str] = None
    note: str = ""
    status: Literal["PENDING", "APPROVED", "HELD", "PAID"] = "APPROVED"


class EvidenceRecord(Model):
    ref: str                                   # unique and stable, "<kind>:<id>"
    system: System
    summary: str                               # one plain sentence for the screen
    data: dict[str, Any] = Field(default_factory=dict)


class ToolResult(Model):
    ok: bool
    tool: str
    records: list[EvidenceRecord] = Field(default_factory=list)   # ok=True and empty means "nothing found"
    error: Optional[str] = None


class ActionResult(Model):
    ok: bool
    kind: ActionKind
    target: str
    detail: str                                # never contains a secret or webhook URL
    simulated: bool = True                     # False only when a real message was sent


# ---- "Try to beat it" -------------------------------------------------------
class FraudStep(Model):
    """One move by a judge playing the fraudster. `person_id` is who is really at the keyboard."""
    kind: Literal["CHANGE_VENDOR_BANK", "CREATE_PAYMENT", "APPROVE_PAYMENT", "SEND_MESSAGE"]
    person_id: str
    as_account: str
    device_id: str
    vendor_id: Optional[str] = None
    amount: Optional[int] = None
    payment_id: Optional[str] = None
    text: Optional[str] = None
    recipient_id: Optional[str] = None         # SEND_MESSAGE: the employee it is sent to
    at: Optional[str] = None                   # when it happens; None means the company clock's "now"


class Option(Model):
    id: str
    label: str
    owner_id: Optional[str] = None             # account/device owner's employee id


class SandboxOptions(Model):
    sandbox_id: str
    people: list[Option]
    accounts: list[Option]
    devices: list[Option]
    vendors: list[Option]


class StepResult(Model):
    ok: bool
    detail: str
    payment_id: Optional[str] = None           # set by CREATE_PAYMENT


# ---- backend -> frontend ----------------------------------------------------
class RuleResult(Model):
    rule_id: RuleId
    status: RuleStatus
    reason: str
    refs: list[str] = Field(default_factory=list)


class GraphNode(Model):
    id: str
    kind: Literal["PERSON", "ACCOUNT", "DEVICE", "PAYMENT", "VENDOR", "EVENT"]
    label: str
    flagged: bool = False


class GraphEdge(Model):
    source: str
    target: str
    label: str
    refs: list[str] = Field(default_factory=list)
    flagged: bool = False


class Graph(Model):
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)


class ProposedAction(Model):
    action_id: str
    kind: ActionKind
    target: str
    reason: str
    result: Optional[ActionResult] = None      # filled after a human approves


class Case(Model):
    case_id: str
    sandbox_id: Optional[str] = None
    title: str
    status: CaseStatus
    payment: Payment
    rules: list[RuleResult] = Field(default_factory=list)
    verdict: Optional[Verdict] = None          # None until investigated
    explanation: str = ""
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    graph: Graph = Field(default_factory=Graph)
    actions: list[ProposedAction] = Field(default_factory=list)
    decided_by: Optional[str] = None           # the name typed by whoever approved or declined
    decided_at: Optional[str] = None


class RunStarted(Model):
    run_id: str


class StepEvent(Model):
    """One server-sent event. `seq` starts at 1 and rises by 1. The last event is always `done`."""
    seq: int
    type: Literal["thought", "tool_call", "tool_result", "rule", "graph", "verdict", "error", "done"]
    text: str = ""
    source: Literal["live", "recorded"] = "live"   # the screen must label recorded runs
    tool: Optional[str] = None
    args: Optional[dict[str, Any]] = None
    records: list[EvidenceRecord] = Field(default_factory=list)
    rule: Optional[RuleResult] = None
    graph: Optional[Graph] = None              # full graph so far, not a diff
    case: Optional[Case] = None                # set on verdict and done


class Decision(Model):
    decision: Literal["APPROVE", "REJECT"]
    approver: str
    action_ids: list[str] = Field(default_factory=list)
    note: str = ""


class SubmitResult(Model):
    case_id: str                               # investigate this next, whether or not a rule fired


class EvalRow(Model):
    label: str
    payment_id: str
    expected: Verdict
    rules_only: Verdict
    agent: Verdict


class EvalReport(Model):
    generated_at: Optional[str] = None         # None means the evaluation has not been run
    rows: list[EvalRow] = Field(default_factory=list)
    rules_only_correct: int = 0
    agent_correct: int = 0


# ---- stage 2 ----------------------------------------------------------------
class AccessRisk(Model):
    """A weakness that exists before any fraud happens."""
    risk_id: str
    kind: Literal["CAN_DO_BOTH", "LEAVER_ACTIVE", "SHARED_LOGIN"]
    person_id: str
    person_name: str
    summary: str
    accounts: list[str] = Field(default_factory=list)
    used: bool = False                         # True when the records show it was actually used
    records: list[EvidenceRecord] = Field(default_factory=list)
    fix: str = ""                              # one plain sentence: what closes it, once a person approves
    closed_by: Optional[str] = None            # who approved the fix, or None while it is still open


class RedTeamRound(Model):
    """One attack by the AI fraudster. verdict CLEARED means the attack got through."""
    number: int
    strategy: str                              # the attacker's plan in plain words
    source: Literal["llm", "scripted"]
    steps: list[FraudStep]
    payment_id: str
    verdict: Verdict
    investigated_by: Literal["agent", "rules_only"]
    lesson: str = ""                           # what the attacker tries differently next


class RedTeamReport(Model):
    generated_at: Optional[str] = None         # None means it has not been run
    rounds: list[RedTeamRound] = Field(default_factory=list)

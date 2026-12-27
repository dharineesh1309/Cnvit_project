// Mirrors contract/models.py. contract/tests/test_contract.py fails if fields drift apart.
export type RuleId = "R1_SAME_PERSON" | "R2_LEAVER_ACCESS" | "R3_NO_SENIOR_APPROVAL" | "R4_BANK_CHANGE_BEFORE_PAY";
export type RuleStatus = "FIRED" | "NOT_FIRED" | "UNKNOWN";
export type Verdict = "VIOLATION" | "CLEARED" | "NEEDS_HUMAN";
export type CaseStatus = "OPEN" | "INVESTIGATING" | "AWAITING_APPROVAL" | "ACTIONED" | "CLEARED" | "REJECTED";
export type ActionKind = "HOLD_PAYMENT" | "LOCK_ACCOUNT" | "SEND_ALERT";
export type System = "HR" | "ERP" | "PAYMENTS" | "LOGIN" | "DOOR" | "MESSAGES";

export interface Payment {
  payment_id: string;
  vendor_id: string;
  vendor_name: string;
  amount: number;
  created_by_account: string;
  created_at: string;
  approved_by_account: string | null;
  approved_at: string | null;
  note: string;
  status: "PENDING" | "APPROVED" | "HELD" | "PAID";
}
export interface EvidenceRecord {
  ref: string;
  system: System;
  summary: string;
  data: Record<string, unknown>;
}
export interface ActionResult {
  ok: boolean;
  kind: ActionKind;
  target: string;
  detail: string;
  simulated: boolean;
}
export interface FraudStep {
  kind: "CHANGE_VENDOR_BANK" | "CREATE_PAYMENT" | "APPROVE_PAYMENT" | "SEND_MESSAGE";
  person_id: string;
  as_account: string;
  device_id: string;
  vendor_id?: string | null;
  amount?: number | null;
  payment_id?: string | null;
  text?: string | null;
  recipient_id?: string | null;
  at?: string | null;
}
export interface Option {
  id: string;
  label: string;
  owner_id: string | null;
}
export interface SandboxOptions {
  sandbox_id: string;
  people: Option[];
  accounts: Option[];
  devices: Option[];
  vendors: Option[];
}
export interface StepResult {
  ok: boolean;
  detail: string;
  payment_id: string | null;
}
export interface RuleResult {
  rule_id: RuleId;
  status: RuleStatus;
  reason: string;
  refs: string[];
}
export interface GraphNode {
  id: string;
  kind: "PERSON" | "ACCOUNT" | "DEVICE" | "PAYMENT" | "VENDOR" | "EVENT";
  label: string;
  flagged: boolean;
}
export interface GraphEdge {
  source: string;
  target: string;
  label: string;
  refs: string[];
  flagged: boolean;
}
export interface Graph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}
export interface ProposedAction {
  action_id: string;
  kind: ActionKind;
  target: string;
  reason: string;
  result: ActionResult | null;
}
export interface Case {
  case_id: string;
  sandbox_id: string | null;
  title: string;
  status: CaseStatus;
  payment: Payment;
  rules: RuleResult[];
  verdict: Verdict | null;
  explanation: string;
  evidence: EvidenceRecord[];
  graph: Graph;
  actions: ProposedAction[];
  decided_by: string | null;
  decided_at: string | null;
}
export interface RunStarted {
  run_id: string;
}
export interface StepEvent {
  seq: number;
  type: "thought" | "tool_call" | "tool_result" | "rule" | "graph" | "verdict" | "error" | "done";
  text: string;
  source: "live" | "recorded";
  tool: string | null;
  args: Record<string, unknown> | null;
  records: EvidenceRecord[];
  rule: RuleResult | null;
  graph: Graph | null;
  case: Case | null;
}
export interface Decision {
  decision: "APPROVE" | "REJECT";
  approver: string;
  action_ids: string[];
  note: string;
}
export interface SubmitResult {
  case_id: string;
}
export interface EvalRow {
  label: string;
  payment_id: string;
  expected: Verdict;
  rules_only: Verdict;
  agent: Verdict;
}
export interface EvalReport {
  generated_at: string | null;
  rows: EvalRow[];
  rules_only_correct: number;
  agent_correct: number;
}
// ---- stage 2 ----
export interface AccessRisk {
  risk_id: string;
  kind: "CAN_DO_BOTH" | "LEAVER_ACTIVE" | "SHARED_LOGIN";
  person_id: string;
  person_name: string;
  summary: string;
  accounts: string[];
  used: boolean;
  records: EvidenceRecord[];
  fix: string;
  closed_by: string | null;
}
export interface RedTeamRound {
  number: number;
  strategy: string;
  source: "llm" | "scripted";
  steps: FraudStep[];
  payment_id: string;
  verdict: Verdict;
  investigated_by: "agent" | "rules_only";
  lesson: string;
}
export interface RedTeamReport {
  generated_at: string | null;
  rounds: RedTeamRound[];
}

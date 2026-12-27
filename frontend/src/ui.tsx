// Words, formats and small pieces shared by the screens.
import type { ReactNode } from "react";
import type { Case, CaseStatus, RuleId, RuleStatus, System, Verdict } from "../../contract/types";

const IST = "Asia/Kolkata";
export const money = (n: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(n);
const valid = (at: unknown) => (typeof at === "string" && !Number.isNaN(Date.parse(at)) ? new Date(at) : null);
export const clock = (at: unknown) =>
  valid(at)?.toLocaleTimeString("en-GB", { timeZone: IST, hour: "2-digit", minute: "2-digit" }) ?? "";
export const date = (at: unknown) =>
  valid(at)?.toLocaleDateString("en-GB", { timeZone: IST, day: "numeric", month: "short", year: "numeric" }) ?? "";
/** YYYY-MM-DD in India, which is how the backend asks about a day. */
export const dayKey = (at: unknown) => valid(at)?.toLocaleDateString("en-CA", { timeZone: IST }) ?? "";

export const RULES: Record<RuleId, string> = {
  R1_SAME_PERSON: "Two different people must be involved",
  R2_LEAVER_ACCESS: "Nobody may use a leaver's login",
  R3_NO_SENIOR_APPROVAL: "Large payments need a senior approver",
  R4_BANK_CHANGE_BEFORE_PAY: "Bank details must not change just before payment",
};
/** Why a payment was flagged. Nothing has been checked at this point, so these are suspicions. */
export const SUSPICION: Record<RuleId, string> = {
  R1_SAME_PERSON: "Both logins may be one person",
  R2_LEAVER_ACCESS: "Login may belong to someone who left",
  R3_NO_SENIOR_APPROVAL: "Approver may not be senior enough",
  R4_BANK_CHANGE_BEFORE_PAY: "Bank details changed just before",
};
export const RULE_STATUS: Record<RuleStatus, string> = { FIRED: "Broken", NOT_FIRED: "Kept", UNKNOWN: "Unclear" };
export const VERDICT: Record<Verdict, string> = {
  VIOLATION: "This breaks company rules",
  NEEDS_HUMAN: "A person needs to look at this",
  CLEARED: "This payment is fine",
};
export const VERDICT_SHORT: Record<Verdict, string> = { VIOLATION: "Violation", NEEDS_HUMAN: "Needs a person", CLEARED: "Cleared" };
export const STATUS: Record<CaseStatus, string> = {
  OPEN: "Not checked yet",
  INVESTIGATING: "Checking now",
  AWAITING_APPROVAL: "Waiting for a decision",
  ACTIONED: "Action taken",
  CLEARED: "Cleared",
  REJECTED: "Closed without action",
};
export const SYSTEM: Record<System, string> = {
  HR: "HR", ERP: "Supplier records", PAYMENTS: "Payments", LOGIN: "Logins", DOOR: "Office door", MESSAGES: "Messages",
};
export const tone = (v: Verdict | RuleStatus | null) =>
  v === "VIOLATION" || v === "FIRED" ? "bad" : v === "CLEARED" || v === "NOT_FIRED" ? "ok" : "warn";

export const message = (e: unknown) => {
  const text = e instanceof Error ? e.message : String(e);
  return text === "Failed to fetch" ? "Can't reach the server. Check your connection and try again." : text;
};

export function Problem({ text, retry, label = "Try again" }: { text: string; retry?: () => void; label?: string }) {
  return (
    <div className="problem" role="alert">
      <p>{text}</p>
      {retry && <button type="button" className="btn" onClick={retry}>{label}</button>}
    </div>
  );
}

/** A button that opens the record behind a claim. */
export function Ref({ id, pick, selected }: { id: string; pick: (ref: string) => void; selected: string }) {
  const nothing = id.startsWith("none:");
  return (
    <button type="button" className="ref" aria-pressed={selected === id} onClick={() => pick(id)}
      title="Show this record">
      {nothing ? "nothing found" : id.split(":").slice(1).join(":")}
    </button>
  );
}

/** Turns "[login:L-02]" inside an explanation into a button. Everything else stays plain text. */
export function Cited({ text, known, ...ref }: { text: string; known: Set<string>; pick: (ref: string) => void; selected: string }) {
  const parts: ReactNode[] = [];
  let last = 0;
  // The full stop after a record travels with it, so it never starts a line on its own.
  for (const m of text.matchAll(/\s*\[([^[\]\s]+:[^[\]]+)\]([.,;:]?)/g)) {
    if (!known.has(m[1])) continue;
    parts.push(text.slice(last, m.index), " ", <span key={m.index} className="cite"><Ref id={m[1]} {...ref} />{m[2]}</span>);
    last = m.index + m[0].length;
  }
  return <>{parts}{text.slice(last)}</>;
}

/** Who was really at the keyboard in a practice company. Kept in this browser only: the agent is never told. */
export interface Truth { maker: string; approver: string }
export const truth = {
  save: (caseId: string, t: Truth) => { try { sessionStorage.setItem(`truth:${caseId}`, JSON.stringify(t)); } catch { /* private window */ } },
  read: (caseId: string): Truth | null => { try { return JSON.parse(sessionStorage.getItem(`truth:${caseId}`) ?? "null"); } catch { return null; } },
};

export const people = (c: Case) => [c.payment.created_by_account, c.payment.approved_by_account ?? "nobody"] as const;

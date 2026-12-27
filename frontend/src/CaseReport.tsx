import type { Case } from "../../contract/types";
import { clock, date, money, RULES, RULE_STATUS, STATUS, SYSTEM, VERDICT } from "./ui";

/** A self-contained copy of the facts available when the case was checked. */
export function CaseReport({ c }: { c: Case }) {
  const p = c.payment;
  return (
    <article className="print-report" aria-label="Printable case report">
      <header>
        <p>TwoKeys · Case report</p>
        <h1>{money(p.amount)} to {p.vendor_name}</h1>
        <p>Case {c.case_id} · {STATUS[c.status]}{c.sandbox_id ? " · Practice company" : ""}</p>
      </header>
      <section>
        <h2>Payment</h2>
        <dl>
          <div><dt>Payment</dt><dd>{p.payment_id}</dd></div>
          <div><dt>Created</dt><dd>{p.created_by_account} · {date(p.created_at)} {clock(p.created_at)} IST</dd></div>
          <div><dt>Approved</dt><dd>{p.approved_by_account ?? "Nobody"}{p.approved_at ? ` · ${date(p.approved_at)} ${clock(p.approved_at)} IST` : ""}</dd></div>
        </dl>
      </section>
      <section>
        <h2>{c.verdict ? VERDICT[c.verdict] : "Not investigated"}</h2>
        <p>{c.explanation}</p>
        <h3>Rule results</h3>
        <ul>
          {c.rules.map((r) => <li key={r.rule_id}>
            <strong>{RULES[r.rule_id]} · {RULE_STATUS[r.status]}</strong>
            <p>{r.reason}</p>
            <p>Records: {r.refs.join(", ") || "None cited"}</p>
          </li>)}
        </ul>
      </section>
      <section>
        <h2>Evidence</h2>
        <ul>{c.evidence.map((r) => <li key={r.ref}>
          <strong>{r.ref} · {SYSTEM[r.system]}</strong>
          <p>{r.summary}</p>
          <dl>{Object.entries(r.data).map(([key, value]) => <div key={key}>
            <dt>{key.replaceAll("_", " ")}</dt>
            <dd>{typeof value === "object" ? JSON.stringify(value) : String(value)}</dd>
          </div>)}</dl>
        </li>)}</ul>
      </section>
      <section>
        <h2>Actions</h2>
        <p>{c.decided_by ? `${c.status === "REJECTED" ? "Declined" : "Approved"} by ${c.decided_by}, ${date(c.decided_at)} ${clock(c.decided_at)} IST` : "Nobody has decided yet."}</p>
        {c.actions.length ? <ul>{c.actions.map((a) => <li key={a.action_id}>
          <strong>{a.kind.replaceAll("_", " ")} · {a.target}</strong>
          <p>{a.reason}</p>
          <p>{a.result ? `${a.result.simulated ? "Simulated" : "Actual"} · ${a.result.ok ? "Done" : "Failed"} · ${a.result.detail}` : "Not performed"}</p>
        </li>)}</ul> : <p>No actions proposed.</p>}
      </section>
      <footer>Synthetic company data · TwoKeys</footer>
    </article>
  );
}
import { useCallback, useEffect, useState } from "react";
import type { Case } from "../../contract/types";
import { api } from "./api";
import { date, message, money, Problem, RULE_STATUS, RULES, STATUS, SUSPICION, tone, VERDICT_SHORT } from "./ui";

export function Cases() {
  const [cases, setCases] = useState<Case[] | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    setError("");
    api.cases().then(setCases, (e) => setError(message(e)));
  }, []);
  useEffect(load, [load]);
  const first = cases?.find((c) => c.case_id === "C-P-01") ?? cases?.[0];

  return (
    <>
      <section className="intro">
        <h1>Two logins approved this payment. Was it really two people?</h1>
        <p className="lead">An AI agent checks logins, leave, office doors and messages, then shows you the records.</p>
        <div className="row">
          {first && <a className="btn btn--primary" href={`#/case/${first.case_id}`}>See the borrowed login case</a>}
          <a className="btn" href="#/beat">Try to beat it</a>
        </div>
      </section>

      <section aria-labelledby="cases-h">
        <h2 id="cases-h">Flagged payments</h2>
        {error ? <Problem text={error} retry={load} />
          : !cases ? <div className="skeleton" role="status"><span className="visually-hidden">Loading payments</span></div>
          : !cases.length ? <p className="empty">No payment has been flagged. Make a suspicious one under “Try to beat it”.</p>
          : (
            <table className="table">
              <thead>
                <tr><th scope="col">Payment</th><th scope="col">Created by</th><th scope="col">Approved by</th><th scope="col">Why it was flagged</th><th scope="col">Status</th></tr>
              </thead>
              <tbody>
                {cases.map((c) => (
                  <tr key={c.case_id}>
                    <th scope="row">
                      <a href={`#/case/${c.case_id}`}>{c.payment.vendor_name}</a>
                      <span className="measured">{money(c.payment.amount)}</span>
                      <span className="fine">{date(c.payment.created_at)}</span>
                    </th>
                    <td data-label="Created by" className="measured login">{c.payment.created_by_account}</td>
                    <td data-label="Approved by" className="measured login">{c.payment.approved_by_account ?? "nobody"}</td>
                    <td data-label="Why it was flagged">
                      {c.rules.filter((r) => r.status !== "NOT_FIRED").map((r) => <span className="line" key={r.rule_id}>{c.verdict ? `${RULE_STATUS[r.status]}: ${RULES[r.rule_id]}` : SUSPICION[r.rule_id]}</span>)}
                      {!c.rules.some((r) => r.status !== "NOT_FIRED") && <span className="fine">Nothing left to explain</span>}
                    </td>
                    <td data-label="Status">
                      {c.verdict && <span className={`chip ${tone(c.verdict)}`}>{VERDICT_SHORT[c.verdict]}</span>}
                      <span className="line fine">{STATUS[c.status]}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </section>
    </>
  );
}

import { useCallback, useEffect, useState } from "react";
import type { EvalReport, Verdict } from "../../contract/types";
import { api } from "./api";
import { pose } from "./Glass";
import { date, message, Problem, VERDICT_SHORT } from "./ui";

export function Exam() {
  const [report, setReport] = useState<EvalReport | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    setError("");
    api.evalReport().then(setReport, (e) => setError(message(e)));
  }, []);
  useEffect(load, [load]);
  useEffect(() => pose({ gap: 1, small: true }), []);

  const cell = (got: Verdict, want: Verdict) => (
    <span className={got === want ? "ok-text" : "bad-text"}>{VERDICT_SHORT[got]}{got === want ? "" : " (wrong)"}</span>
  );
  return (
    <>
      <section className="intro">
        <h1>Is it any good?</h1>
        <p className="lead">We wrote the right answers down first, then let the agent investigate without seeing them.</p>
      </section>
      {error ? <Problem text={error} retry={load} />
        : !report ? <div className="skeleton" role="status"><span className="visually-hidden">Loading results</span></div>
        : !report.generated_at ? <p className="empty">The exam has not been run on this version yet, so there is no score to show.</p>
        : (
          <>
            <dl className="scores">
              <div className="glass"><dt>AI agent, choosing its own checks</dt><dd className="reading">{report.agent_correct} of {report.rows.length}</dd></div>
              <div className="glass"><dt>Fixed checklist, no AI</dt><dd className="reading">{report.rules_only_correct} of {report.rows.length}</dd></div>
            </dl>
            <p className="fine">Run on {date(report.generated_at)}. In both, company rules written in code decide the verdict. The cases are made up by our team.</p>
            <section className="pane glass" aria-label="Every exam case">
            <table className="table">
              <thead><tr><th scope="col">Case</th><th scope="col">Right answer</th><th scope="col">AI agent</th><th scope="col">Checklist</th></tr></thead>
              <tbody>
                {report.rows.map((r) => (
                  <tr key={r.payment_id}>
                    <th scope="row">{r.label}<span className="measured fine">{r.payment_id}</span></th>
                    <td data-label="Right answer">{VERDICT_SHORT[r.expected]}</td>
                    <td data-label="AI agent">{cell(r.agent, r.expected)}</td>
                    <td data-label="Checklist">{cell(r.rules_only, r.expected)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </section>
          </>
        )}
    </>
  );
}

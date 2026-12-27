// Weaknesses the records show before any fraud: who could misuse their access, and whether it has already happened.
import { type FormEvent, useCallback, useEffect, useState } from "react";
import type { AccessRisk, EvidenceRecord } from "../../contract/types";
import { api } from "./api";
import { clock, date, message, Problem, SYSTEM } from "./ui";

const KINDS: [AccessRisk["kind"], string, string, string][] = [
  ["CAN_DO_BOTH", "Can pay without a second person", "They can set up a payment and approve it too, counting every login they have.", "Already happened"],
  ["LEAVER_ACTIVE", "Left, but the login still works", "It should have been switched off on their last day.", "Used after leaving"],
  ["SHARED_LOGIN", "One login, maybe several people", "It was used on someone else's laptop while its owner was on leave, or in two cities within half an hour.", "Needs a check"],
];

const RIGHTS: Record<string, string> = { CREATE_PAYMENT: "create payments", EDIT_VENDOR: "change supplier details", APPROVE_PAYMENT: "approve payments" };
/** What a login may do is the proof here, so it is said in words beside the record. */
const allowed = (r: EvidenceRecord) => {
  const can = ((r.data.rights as string[] | undefined) ?? []).flatMap((x) => RIGHTS[x] ?? []);
  return can.length ? ` It can ${can.join(", ").replace(/, ([^,]*)$/, " and $1")}.` : "";
};

/** Approval lent for a holiday and never taken back. */
const lent = (r: EvidenceRecord) => {
  const h = r.data.handover as { ends_at?: string; revoked?: boolean } | undefined;
  return h && !h.revoked ? `Approval was lent on ${r.data.account_id} until ${date(h.ends_at)} and never taken back.` : "";
};

export function WeakSpots() {
  const [risks, setRisks] = useState<AccessRisk[] | null>(null);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState("");
  const [hint, setHint] = useState({ id: "", text: "" });
  const load = useCallback(() => {
    setError("");
    api.accessRisks().then(setRisks, (e) => setError(message(e)));
  }, []);
  useEffect(load, [load]);

  async function approve(e: FormEvent<HTMLFormElement>, id: string) {
    e.preventDefault();
    if (busy) return;
    if (!name.trim()) {
      setHint({ id, text: "Enter your name first. It goes on the record." });
      return e.currentTarget.querySelector("input")?.focus();
    }
    setBusy(id);
    setHint({ id, text: "" });
    try {
      setRisks(await api.fixRisk(id, name.trim()));
    } catch (x) {
      setHint({ id, text: message(x) });
    } finally {
      setBusy("");
    }
  }

  return (
    <section className="pane glass weak" id="weak-spots" aria-labelledby="weak-h">
      <h2 id="weak-h">Weak spots to close</h2>
      <p className="weak-note" role="status">{risks && risks.length > 0 && `${risks.filter((r) => !r.closed_by).length} of ${risks.length} still open.`} Nothing changes until you approve a fix. Then the scan runs again.</p>
      {error ? <Problem text={error} retry={load} />
        : !risks ? <div className="skeleton" role="status"><span className="visually-hidden">Loading weak spots</span></div>
        : !risks.length ? <p className="empty">Nobody has more access than they should.</p>
        : KINDS.map(([kind, title, why, happened]) => {
            const found = risks.filter((r) => r.kind === kind).sort((a, b) => Number(b.used) - Number(a.used));
            return found.length > 0 && (
              <div className="weak-kind" key={kind}>
                <div><h3>{title}</h3><p className="fine">{why}</p></div>
                <ul className="rules">
                  {found.map((r) => (
                    <li key={r.risk_id}>
                      <details>
                        <summary>
                          <span className="person">{r.person_name}</span>
                          <span className="measured login">{r.accounts.join(", ")}</span>
                          {r.closed_by ? <span className="chip ok">Closed</span>
                            : <span className={`chip ${r.used && kind !== "SHARED_LOGIN" ? "bad" : "warn"}`}>{r.used ? happened : "Not used yet"}</span>}
                        </summary>
                        {r.records.map(lent).filter(Boolean).map((t) => <p key={t}>{t}</p>)}
                        <ul className="proof">
                          {r.records.map((e) => (
                            <li key={e.ref}><span className="fine">{SYSTEM[e.system]}</span><span>{e.summary}{allowed(e)}{e.data.exit_date && !e.summary.includes("left on") ? ` Left on ${date(e.data.exit_date)}.` : ""}</span>
                              <span className="measured fine">{e.data.at ? `${clock(e.data.at)}, ${date(e.data.at)}` : ""}</span></li>
                          ))}
                        </ul>
                        {r.closed_by ? <p><span className="ok-text">Closed by a fix that {r.closed_by} approved.{kind !== "SHARED_LOGIN" && " The scan no longer finds it."}</span> <span className="fine">Simulated. It opens again after five minutes for the next visitor.</span></p> : (
                          <form className="fix" onSubmit={(e) => approve(e, r.risk_id)}>
                            <p>{r.fix}</p>
                            <label className="field">Your name
                              <input name="approver" autoComplete="name" maxLength={100} value={name} onChange={(e) => { setName(e.target.value); setHint({ id: "", text: "" }); }} />
                            </label>
                            <button type="submit" className="btn btn--primary" disabled={!!busy}>{busy === r.risk_id ? "Working" : "Approve this fix"}</button>
                            <p className="hint" role="alert">{hint.id === r.risk_id && hint.text}</p>
                          </form>
                        )}
                      </details>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
    </section>
  );
}

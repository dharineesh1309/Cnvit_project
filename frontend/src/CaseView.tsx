import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Case, EvidenceRecord, StepEvent } from "../../contract/types";
import { api } from "./api";
import { pose } from "./Glass";
import { Keys } from "./Keys";
import { CaseReport } from "./CaseReport";
import { EvidenceMap } from "./Map";
import {
  Cited, clock, date, message, money, people, Problem, Ref, RULE_STATUS, RULES, STATUS, SYSTEM, tone, truth, VERDICT,
} from "./ui";
import { useRun } from "./useRun";

type Picking = { pick: (ref: string) => void; selected: string };

export function CaseView({ id }: { id: string }) {
  const [loaded, setLoaded] = useState<Case | null>(null);
  const [problem, setProblem] = useState("");
  const [selected, setSelected] = useState("");
  const run = useRun(id);
  const { start } = run;

  const load = useCallback(() => {
    setProblem("");
    api.case(id).then((c) => {
      setLoaded(c);
      // a sandbox payment was just submitted to be checked; a running one was interrupted by a refresh
      if (c.status === "INVESTIGATING" || (c.status === "OPEN" && c.sandbox_id)) start();
    }, (e) => setProblem(message(e)));
  }, [id, start]);
  useEffect(load, [load]);

  const ended = run.events.findLast((e) => e.type === "done")?.case;
  useEffect(() => {
    // watching a decided case again replays the state before the decision, which must not come back
    if (ended) setLoaded((now) => (now && (now.status === "ACTIONED" || now.status === "REJECTED") ? now : ended));
  }, [ended]);

  // the keys behind the page say what is known so far: two people, one person, or nobody can tell
  const same = loaded?.rules.find((r) => r.rule_id === "R1_SAME_PERSON")?.status;
  const steps = run.events.length;
  useEffect(() => pose(run.running ? { gap: Math.max(0.4, 1 - steps * 0.014), small: true }
    : !loaded?.verdict ? { gap: 1, small: true }
    : same === "FIRED" ? { gap: 0, alarm: 1, small: true }
    : same === "UNKNOWN" ? { gap: 0.2, lean: 0.25, small: true }
    : { gap: 1, small: true }), [run.running, steps, loaded?.verdict, same]);

  const evidence = useMemo(() => {
    if (!run.running && loaded?.verdict) return loaded.evidence;
    const all = new Map<string, EvidenceRecord>();
    for (const e of run.events) for (const r of e.records) all.set(r.ref, r);
    return [...all.values()];
  }, [run.events, run.running, loaded]);

  const pick = useCallback((ref: string) => {
    setSelected(ref);
    requestAnimationFrame(() => document.getElementById(`record-${ref}`)?.scrollIntoView({
      block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
    }));
  }, []);

  if (problem) {
    return (
      <section className="intro">
        <h1>We can't open this case</h1>
        <Problem text={problem} retry={load} />
        <p><a href="#/">Back to all cases</a></p>
      </section>
    );
  }
  if (!loaded) return <div className="skeleton tall" role="status"><span className="visually-hidden">Loading the case</span></div>;

  const p = loaded.payment;
  const done = !run.running && loaded.verdict ? loaded : null;
  const graph = done?.graph ?? run.events.findLast((e) => e.graph)?.graph ?? { nodes: [], edges: [] };
  const picking = { pick, selected };
  const amounts = Object.fromEntries(evidence.filter((r) => r.ref.startsWith("payment:")).map((r) => [r.ref, Number(r.data.amount)]));
  const [maker, approver] = people(loaded);
  const fresh = !run.running && !done;

  return (
    <>
      <section className="case-head">
        <p className="fine"><a href={loaded.sandbox_id ? "#/beat" : "#/"}>{loaded.sandbox_id ? "Back to Try to beat it" : "All cases"}</a></p>
        <h1><span className="sum">{money(p.amount)}</span> to {p.vendor_name}</h1>
        <p>
          <span className="measured login">{maker}</span> created it at {clock(p.created_at)} and{" "}
          <span className="measured login">{approver}</span> approved it{p.approved_at ? ` at ${clock(p.approved_at)} on ${date(p.approved_at)}` : ""}.
        </p>
        <div className="row">
          {fresh && <button type="button" className="btn btn--primary" onClick={start}>Investigate</button>}
          {run.running && <button type="button" className="btn" onClick={run.skip}>Skip ahead</button>}
          {done && <button type="button" className="btn" onClick={start}>Watch it again</button>}
          {done && <button type="button" className="btn" onClick={() => window.print()}>Print case report</button>}
          <span className="fine" role="status">
            {run.running ? "The agent is checking the records" : done ? STATUS[loaded.status] : "Nobody has looked into this yet"}
          </span>
        </div>
        {run.error && <Problem text={run.error} retry={start} />}
      </section>

      {done && <CaseReport c={done} />}
      {done && <Answer c={done} {...picking} />}
      {done && <Reveal c={done} />}

      <div className={`split${run.running ? " running" : ""}`}>
        <section className="pane glass" aria-labelledby="trail-h">
          <h2 id="trail-h">What the agent did</h2>
          {run.events.length ? <Trail events={run.events} running={run.running} {...picking} />
            : done ? <p className="empty">This case was already investigated. Press “Watch it again” to see each step.</p>
            : <p className="empty">Each check appears here as the agent makes it.</p>}
        </section>
        <div className="side">
          <section className="pane glass" aria-labelledby="keys-h">
            <h2 id="keys-h">Two logins, how many people?</h2>
            <Keys payment={p} evidence={evidence.length ? evidence : loaded.evidence} waiting={run.running} {...picking} />
          </section>
          {done && done.status !== "CLEARED" && <Approval c={done} onDone={setLoaded} />}
          <section className="pane glass" aria-labelledby="map-h">
            <h2 id="map-h">How it connects</h2>
            <EvidenceMap graph={graph} amounts={amounts} {...picking} />
            {graph.edges.some((e) => e.flagged) && <p className="fine">Thick red lines come from records that show a broken rule.</p>}
          </section>
          <Records evidence={evidence} {...picking} />
        </div>
      </div>
    </>
  );
}

function Answer({ c, ...picking }: { c: Case } & Picking) {
  const known = new Set(c.evidence.map((r) => r.ref));
  const text = c.explanation.replace(/^(This payment breaks company rules|The records can't settle this, so a person needs to look|Nothing here breaks a rule)\.\s*/, "");
  return (
    <section className={`answer glass ${tone(c.verdict)}`} aria-labelledby="answer-h">
      <h2 id="answer-h" className="verdict">{VERDICT[c.verdict!]}</h2>
      <p className="lead"><Cited text={text} known={known} {...picking} /></p>
      <ul className="rules">
        {c.rules.map((r) => (
          <li key={r.rule_id}>
            <details open={r.status !== "NOT_FIRED"}>
              <summary><span className={`chip ${tone(r.status)}`}>{RULE_STATUS[r.status]}</span>{RULES[r.rule_id]}</summary>
              <p>{r.reason}</p>
              <p className="refs">{r.refs.map((ref) => <Ref key={ref} id={ref} {...picking} />)}</p>
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Practice companies only: the visitor knows who was really typing, so say whether the agent got it right. */
function Reveal({ c }: { c: Case }) {
  const t = c.sandbox_id ? truth.read(c.case_id) : null;
  if (!t?.maker || !t.approver) return null;
  const one = t.maker === t.approver, cleared = c.verdict === "CLEARED";
  const spotted = c.rules.some((r) => r.rule_id === "R1_SAME_PERSON" && r.status !== "NOT_FIRED");
  return (
    <section className="panel glass" aria-labelledby="real-h">
      <h2 id="real-h">{one ? (cleared ? "You beat us" : "You were stopped") : "What really happened"}</h2>
      <p>{one ? `${t.maker} really made both moves, using two logins.` : `${t.maker} created it and ${t.approver} approved it. They really were two people.`}{" "}
        {one ? (cleared ? "This check found nothing that gave it away."
            : spotted ? "The agent noticed that the two logins may be one person." : "It was stopped by a different rule, not because of the borrowed login.")
          : cleared ? "The agent was right to leave them alone."
          : spotted ? "The records left room for doubt, so the agent asked for a person to check." : "It was stopped by a different rule."}</p>
      <p className="fine">The agent was never told this. Only your browser knows.</p>
    </section>
  );
}

function Trail({ events, running, ...picking }: { events: StepEvent[]; running: boolean } & Picking) {
  const recorded = events.some((e) => e.source === "recorded");
  const live = events.some((e) => e.source === "live");
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => { // keep the newest step in view while it runs
    if (running && list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [events, running]);
  const steps = events.filter((e) => ["thought", "tool_call", "rule", "error"].includes(e.type) && (e.type !== "rule" || e.rule?.status !== "NOT_FIRED"))
    // a rule is sent again when its reason grows; the first time is the news
    .filter((e, i, all) => e.type !== "rule" || all.findIndex((x) => x.rule?.rule_id === e.rule?.rule_id && x.rule?.status === e.rule?.status) === i);
  return (
    <>
      <p className="source">
        <span className={`chip ${recorded ? "warn" : "cool"}`}>{recorded ? "Recorded" : "Live AI"}</span>
        <span className="fine">
          {!recorded ? "The AI is choosing each check as you watch." : live ? "The AI stopped partway, so a fixed checklist finished the job."
            : "This is a replay or a fixed checklist, not the AI working live."}
        </span>
      </p>
      <ol className="trail long" ref={list} tabIndex={0} aria-label="Steps" aria-live="polite">
        {steps.map((e) => {
          if (e.type === "thought") return <li key={e.seq} className="thought">{e.text}</li>;
          if (e.type === "error") return <li key={e.seq} className="thought bad-text">{e.text}</li>;
          if (e.type === "rule") {
            return (
              <li key={e.seq} className={`found ${tone(e.rule!.status)}`}>
                <strong>{e.rule!.status === "FIRED" ? "Rule broken" : "Can't be settled"}: {RULES[e.rule!.rule_id]}</strong>
              </li>
            );
          }
          const result = events.find((x) => x.type === "tool_result" && x.seq > e.seq);
          return (
            <li key={e.seq}>
              <p>{e.text}</p>
              {!result ? <p className="fine">Looking</p>
                : !result.records.length ? <p className="fine">{result.text}</p>
                : <ul>{result.records.slice(0, 3).map((r) => <li key={r.ref}>{r.summary} <Ref id={r.ref} {...picking} /></li>)}
                    {result.records.length > 3 && <li className="fine">and {result.records.length - 3} more</li>}</ul>}
            </li>
          );
        })}
        {running && steps[steps.length - 1]?.type !== "tool_call" && <li className="fine">Working</li>}
      </ol>
    </>
  );
}

const ACTION = { HOLD_PAYMENT: "Hold the payment", LOCK_ACCOUNT: "Lock the login", SEND_ALERT: "Alert the finance controller" } as const;

function Approval({ c, onDone }: { c: Case; onDone: (c: Case) => void }) {
  const [chosen, setChosen] = useState(() => new Set(c.actions.map((a) => a.action_id)));
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const open = c.status === "AWAITING_APPROVAL";

  async function decide(decision: "APPROVE" | "REJECT") {
    if (busy) return;
    if (!name.trim()) {
      setError("Enter your name first. It goes on the record.");
      document.getElementById("approver")?.focus();
      return;
    }
    if (decision === "APPROVE" && !chosen.size) return setError("Choose at least one action, or press “Do nothing”.");
    setBusy(true);
    setError("");
    try {
      onDone(await api.decide(c.case_id, { decision, approver: name.trim(), action_ids: decision === "APPROVE" ? [...chosen] : [], note: "" }));
    } catch (e) {
      // someone else may have decided while this form was open: show their outcome, not a dead form
      const now = await api.case(c.case_id).catch(() => null);
      const late = now && (now.status === "ACTIONED" || now.status === "REJECTED");
      setError(late ? "Someone else decided this first. This is what they chose."
        : now && !now.verdict ? "This shared case was reset for the next visitor. Press “Watch it again” to check it again." : message(e));
      if (late) onDone(now);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel glass" aria-labelledby="act-h">
      <h2 id="act-h">{open ? "Your decision" : c.status === "REJECTED" ? "Closed without action" : "What was done"}</h2>
      {open && <p className="fine">Nothing happens until you approve it.</p>}
      {c.decided_by && <p className="fine">Decided by {c.decided_by} at {clock(c.decided_at)}, {date(c.decided_at)}.</p>}
      <ul className="actions">
        {c.actions.filter((a) => open || a.result || c.status !== "ACTIONED").map((a) => (
          <li key={a.action_id}>
            <label>
              {open && (
                <input type="checkbox" name={a.action_id} checked={chosen.has(a.action_id)} disabled={busy}
                  onChange={() => setChosen((s) => { const n = new Set(s); if (!n.delete(a.action_id)) n.add(a.action_id); return n; })} />
              )}
              <span>
                {ACTION[a.kind]} {a.kind !== "SEND_ALERT" && <span className="measured login">{a.target}</span>}
                <span className="line fine">{a.reason}</span>
              </span>
            </label>
            {a.result && (
              <p className={a.result.ok ? "ok-text" : "bad-text"}>
                {a.result.ok ? "Done" : `Not done. ${a.result.detail}`}
                {a.result.ok && a.result.simulated && <span className="chip warn">Simulated</span>}
              </p>
            )}
          </li>
        ))}
      </ul>
      {open && (
        <form onSubmit={(e) => { e.preventDefault(); decide("APPROVE"); }}>
          <label className="field" htmlFor="approver">Your name
            <input id="approver" name="approver" autoComplete="name" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <div className="row">
            <button type="submit" className="btn btn--primary" disabled={busy}>{busy ? "Working" : "Approve"}</button>
            <button type="button" className="btn" disabled={busy} onClick={() => decide("REJECT")}>Do nothing</button>
          </div>
        </form>
      )}
      <p className="hint" role="alert">{error}</p>
    </section>
  );
}

const HIDE = new Set(["at", "start", "end", "date"]);
const words = (k: string) => k.replaceAll("_", " ").replace(/ id$/, "");
const value = (k: string, v: unknown) => (k === "amount" || k === "limit" ? money(Number(v)) : k.endsWith("_at") && v ? `${clock(v)}, ${date(v)}` : v === null || v === "" ? "none" : typeof v === "boolean" ? (v ? "yes" : "no") : Array.isArray(v) ? v.join(", ") || "none" : String(v));

function Records({ evidence, pick, selected }: { evidence: EvidenceRecord[] } & Picking) {
  if (!evidence.length) return null;
  return (
    <section className="pane glass" aria-labelledby="rec-h">
      <h2 id="rec-h">Records found</h2>
      <ul className="records">
        {evidence.map((r) => (
          <li key={r.ref} id={`record-${r.ref}`} className={selected === r.ref ? "on" : undefined}>
            <button type="button" aria-expanded={selected === r.ref} onClick={() => pick(selected === r.ref ? "" : r.ref)}>
              <span className="fine">{SYSTEM[r.system]}</span>
              <span>{r.summary}</span>
              <span className="measured fine">{r.data.at ? `${clock(r.data.at)}, ${date(r.data.at)}` : ""}</span>
            </button>
            {selected === r.ref && (
              <dl>
                {Object.entries(r.data).filter(([k]) => !HIDE.has(k)).map(([k, v]) => <div key={k}><dt>{words(k)}</dt><dd className="measured">{value(k, v)}</dd></div>)}
              </dl>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

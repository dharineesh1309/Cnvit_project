// Starter screen that proves the wiring works. Sanjay: replace it with the real design.
import { useEffect, useRef, useState } from "react";
import type { Case, StepEvent } from "../../contract/types";
import { api, watchRun } from "./api";

export function App() {
  const [cases, setCases] = useState<Case[]>([]);
  const [open, setOpen] = useState<Case | null>(null);
  const [events, setEvents] = useState<StepEvent[]>([]);
  const [error, setError] = useState("");
  const stop = useRef<() => void>(() => {});

  const fail = (e: unknown) => setError(e instanceof Error ? e.message : String(e));
  useEffect(() => {
    api.cases().then(setCases, fail);
    return () => stop.current();
  }, []);

  async function investigate(c: Case) {
    stop.current();
    setEvents([]);
    setError("");
    setOpen(c);
    try {
      const { run_id } = await api.investigate(c.case_id);
      stop.current = watchRun(
        run_id,
        (e) => {
          setEvents((all) => [...all, e]);
          if (e.case) setOpen(e.case);
        },
        () => setError("Lost the connection to the investigation."),
      );
    } catch (e) {
      fail(e);
    }
  }

  return (
    <main>
      <h1>TwoKeys</h1>
      <p>Two logins approved this payment. Was it really two people?</p>
      {error && <p role="alert">{error}</p>}
      <ul>
        {cases.map((c) => (
          <li key={c.case_id}>
            {c.title} <button onClick={() => investigate(c)}>Investigate</button>
          </li>
        ))}
      </ul>
      <ol aria-live="polite">
        {events.map((e) => (
          <li key={e.seq}>
            {e.source === "recorded" && "[recorded] "}
            {e.type}: {e.tool} {e.text || e.rule?.reason}
            <ul>{e.records.map((r) => <li key={r.ref}>{r.summary}</li>)}</ul>
          </li>
        ))}
      </ol>
      {open?.verdict && <h2>{open.verdict}</h2>}
    </main>
  );
}

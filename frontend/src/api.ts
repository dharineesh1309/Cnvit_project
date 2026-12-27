// Every backend call lives here, so screens never build URLs themselves.
import type { AccessRisk, Case, Decision, EvalReport, FraudStep, RedTeamReport, RunStarted, SandboxOptions, StepEvent, StepResult, SubmitResult } from "../../contract/types";

async function call<T>(path: string, body?: unknown, method = body === undefined ? "GET" : "POST"): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const detail = await res.json().then((d) => d.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  cases: () => call<Case[]>("/cases"),
  case: (id: string) => call<Case>(`/cases/${id}`),
  investigate: (id: string) => call<RunStarted>(`/cases/${id}/investigate`, undefined, "POST"),
  decide: (id: string, d: Decision) => call<Case>(`/cases/${id}/decision`, d),
  newSandbox: () => call<SandboxOptions>("/sandbox", undefined, "POST"),
  step: (sandboxId: string, s: FraudStep) => call<StepResult>(`/sandbox/${sandboxId}/steps`, s),
  submit: (sandboxId: string, paymentId: string) => call<SubmitResult>(`/sandbox/${sandboxId}/submit`, { payment_id: paymentId }),
  evalReport: () => call<EvalReport>("/eval"),
  accessRisks: () => call<AccessRisk[]>("/access-risks"),
  fixRisk: (id: string, approver: string) => call<AccessRisk[]>(`/access-risks/${encodeURIComponent(id)}/fix`, { approver }),
  redTeam: () => call<RedTeamReport>("/redteam"),
};

/** Streams one investigation. Reconnect automatically, then surface a retry if the connection stays down. */
export function watchRun(runId: string, onEvent: (e: StepEvent) => void, onLost: () => void): () => void {
  const src = new EventSource(`/api/runs/${runId}/events`);
  let last = 0;
  let timeout = 0;
  const close = () => {
    window.clearTimeout(timeout);
    src.close();
  };
  const lost = () => {
    close();
    onLost();
  };
  src.onopen = () => {
    window.clearTimeout(timeout);
    timeout = 0;
  };
  src.onmessage = (m) => {
    let e: StepEvent;
    try { e = JSON.parse(m.data); } catch { lost(); return; }
    if (e.seq <= last) return;
    last = e.seq;
    onEvent(e);
    if (e.type === "done") close();
  };
  src.onerror = () => {
    if (src.readyState === EventSource.CLOSED) lost();
    else if (!timeout) timeout = window.setTimeout(lost, 15000); // once: the browser retries every few seconds, and each retry fails here
  };
  return close;
}

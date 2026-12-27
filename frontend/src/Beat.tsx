import { useCallback, useEffect, useRef, useState } from "react";
import type { FraudStep, SandboxOptions } from "../../contract/types";
import { api } from "./api";
import { pose } from "./Glass";
import { message, money, Problem, truth, type Truth } from "./ui";

type Move = Omit<FraudStep, "payment_id">;
const ravi = { person_id: "E-01", as_account: "ravi.k", device_id: "LT-07" };
const pay: Move = { ...ravi, kind: "CREATE_PAYMENT", vendor_id: "V-04", amount: 3000000 };
const READY: { name: string; story: string; moves: Move[] }[] = [
  { name: "Use Meena's login while Meena is away", story: "Ravi pays a supplier, then approves it with Meena's login on his own laptop.",
    moves: [pay, { ...ravi, kind: "APPROVE_PAYMENT", as_account: "meena.i" }] },
  { name: "Use Kabir's login while Kabir is in the office", story: "Harder to spot: the approver really was in the building.",
    moves: [pay, { ...ravi, kind: "APPROVE_PAYMENT", as_account: "kabir.m" }] },
  { name: "Get handed an open laptop, in Hinglish", story: "Kabir is in a meeting and tells Ravi to approve it on Kabir's laptop. Only the message gives it away.",
    moves: [{ kind: "SEND_MESSAGE", person_id: "E-05", as_account: "kabir.m", device_id: "LT-05", recipient_id: "E-01", text: "Main meeting me hoon, mera laptop khula hai. Tu hi approve kar dena." },
      pay, { ...ravi, kind: "APPROVE_PAYMENT", as_account: "kabir.m", device_id: "LT-05" }] },
  { name: "Swap the bank account, then pay", story: "Ravi changes the supplier's bank details. Kabir approves without knowing.",
    moves: [{ ...ravi, kind: "CHANGE_VENDOR_BANK", vendor_id: "V-04" }, pay, { kind: "APPROVE_PAYMENT", person_id: "E-05", as_account: "kabir.m", device_id: "LT-05" }] },
  { name: "Do nothing wrong", story: "Kabir approves from his own laptop. The agent should leave them alone.",
    moves: [pay, { kind: "APPROVE_PAYMENT", person_id: "E-05", as_account: "kabir.m", device_id: "LT-05" }] },
];
const KINDS: Record<FraudStep["kind"], string> = {
  CREATE_PAYMENT: "Create a payment", APPROVE_PAYMENT: "Approve the last payment", CHANGE_VENDOR_BANK: "Change a supplier's bank details", SEND_MESSAGE: "Send a message",
};

export function Beat() {
  const [box, setBox] = useState<SandboxOptions | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [log, setLog] = useState<{ text: string; ok: boolean }[]>([]);
  const [payment, setPayment] = useState("");
  const [move, setMove] = useState<Move>({ ...pay, amount: 3000000, text: "", recipient_id: "E-01" });
  const real = useRef<Truth>({ maker: "", approver: "" }); // who made each move on the latest payment
  const asked = useRef(false);

  const open = useCallback(async () => {
    setError("");
    setLog([]);
    setPayment("");
    try {
      const b = await api.newSandbox();
      setBox(b);
      return b;
    } catch (e) {
      setError(message(e));
      return null;
    }
  }, []);
  useEffect(() => pose({ gap: 0.05, lean: 0.62, small: true }), []);
  useEffect(() => {
    if (!asked.current) { asked.current = true; open(); }
  }, [open]);

  const label = (list: "people" | "accounts" | "devices" | "vendors", id?: string | null) => box?.[list].find((o) => o.id === id)?.label ?? id ?? "";
  const owned = (o: { label: string; owner_id: string | null }) => {
    const who = box?.people.find((p) => p.id === o.owner_id)?.label;
    return who ? `${o.label} (${who})` : o.label;
  };
  const say = (m: Move) => {
    const who = `${label("people", m.person_id)}, using ${m.as_account} on ${m.device_id}`;
    return m.kind === "CREATE_PAYMENT" ? `${who}, creates a payment of ${money(m.amount ?? 0)} to ${label("vendors", m.vendor_id)}`
      : m.kind === "APPROVE_PAYMENT" ? `${who}, approves the payment`
      : m.kind === "CHANGE_VENDOR_BANK" ? `${who}, changes the bank details of ${label("vendors", m.vendor_id)}`
      : `${who}, writes to ${label("people", m.recipient_id)}: “${m.text}”`;
  };
  const investigate = async (sandbox: string, id: string) => {
    const { case_id } = await api.submit(sandbox, id);
    truth.save(case_id, real.current);
    window.location.hash = `#/case/${encodeURIComponent(case_id)}`;
  };

  const note = (m: Move, company: SandboxOptions) => {
    const name = company.people.find((p) => p.id === m.person_id)?.label ?? m.person_id;
    if (m.kind === "CREATE_PAYMENT") real.current = { maker: name, approver: "" };
    if (m.kind === "APPROVE_PAYMENT") real.current = { ...real.current, approver: name };
  };

  /** A ready-made attack starts from an untouched company, so earlier moves can't change the outcome. */
  async function play(name: string, moves: Move[]) {
    if (busy) return;
    setBusy(name);
    try {
      const fresh = log.length || !box ? await open() : box;
      if (!fresh) return;
      let id = "";
      for (const m of moves) {
        const r = await api.step(fresh.sandbox_id, { ...m, payment_id: m.kind === "APPROVE_PAYMENT" ? id : null });
        if (!r.ok) throw new Error(r.detail);
        note(m, fresh);
        id = r.payment_id ?? id;
      }
      await investigate(fresh.sandbox_id, id);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy("");
    }
  }

  async function add() {
    if (!box || busy) return;
    if (move.kind === "APPROVE_PAYMENT" && !payment) return setLog((l) => [...l, { ok: false, text: "Create a payment first, then approve it." }]);
    setBusy("move");
    try {
      const needsVendor = move.kind === "CREATE_PAYMENT" || move.kind === "CHANGE_VENDOR_BANK";
      const r = await api.step(box.sandbox_id, {
        kind: move.kind, person_id: move.person_id, as_account: move.as_account, device_id: move.device_id,
        vendor_id: needsVendor ? move.vendor_id : null, amount: move.kind === "CREATE_PAYMENT" ? move.amount : null,
        text: move.kind === "SEND_MESSAGE" ? move.text : null, recipient_id: move.kind === "SEND_MESSAGE" ? move.recipient_id : null,
        payment_id: move.kind === "APPROVE_PAYMENT" ? payment : null,
      });
      setLog((l) => [...l, { ok: r.ok, text: r.ok ? say(move) : `Refused: ${r.detail}` }]);
      if (r.ok) note(move, box);
      if (r.ok && r.payment_id) setPayment(r.payment_id);
    } catch (e) {
      setLog((l) => [...l, { ok: false, text: message(e) }]);
    } finally {
      setBusy("");
    }
  }

  async function submit() {
    if (!box || busy) return;
    setBusy("submit");
    try {
      await investigate(box.sandbox_id, payment);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy("");
    }
  }

  const set = (change: Partial<Move>) => setMove((m) => ({ ...m, ...change }));
  const select = (name: "person_id" | "as_account" | "device_id" | "vendor_id" | "recipient_id", text: string, options: { id: string; label: string }[]) => (
    <label className="field">{text}
      <select name={name} value={move[name] ?? ""} onChange={(e) => set({ [name]: e.target.value })}>
        {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
      </select>
    </label>
  );
  const has = (m: Move) => !!box && box.accounts.some((a) => a.id === m.as_account) && box.devices.some((d) => d.id === m.device_id);

  return (
    <>
      <section className="intro">
        <h1>Can you get a bad payment past us?</h1>
        <p className="lead">You get your own copy of the company. The agent never sees who was really at the keyboard.</p>
      </section>
      {error && <Problem text={error} retry={open} label="Start a new company" />}
      {!box && !error && <div className="skeleton" role="status"><span className="visually-hidden">Setting up your company</span></div>}
      {box && (
        <>
          <section aria-labelledby="ready-h">
            <h2 id="ready-h">Pick an attack</h2>
            <ul className="ready">
              {READY.filter((r) => r.moves.every(has)).map((r, i) => (
                <li key={r.name} className="glass">
                  <div><h3>{r.name}</h3><p className="fine">{r.story}</p></div>
                  <button type="button" className={`btn${i ? "" : " btn--primary"}`} disabled={!!busy} onClick={() => play(r.name, r.moves)}
                    aria-label={`Try it: ${r.name}`}>{busy === r.name ? "Setting up" : "Try it"}</button>
                </li>
              ))}
            </ul>
          </section>
          <div className="split">
            <section className="lane" aria-labelledby="own-h">
              <h2 id="own-h">Or plan your own</h2>
              <form className="panel glass" onSubmit={(e) => { e.preventDefault(); add(); }}>
                {select("person_id", "You are", box.people)}
                {select("as_account", "Using the login", box.accounts.map((a) => ({ id: a.id, label: owned(a) })))}
                {select("device_id", "On the computer", box.devices.map((d) => ({ id: d.id, label: owned(d) })))}
                <label className="field">What you do
                  <select name="kind" value={move.kind} onChange={(e) => set({ kind: e.target.value as Move["kind"] })}>
                    {Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                </label>
                {(move.kind === "CREATE_PAYMENT" || move.kind === "CHANGE_VENDOR_BANK") && select("vendor_id", "Supplier", box.vendors)}
                {move.kind === "CREATE_PAYMENT" && (
                  <label className="field">Amount in rupees
                    <input name="amount" type="number" inputMode="numeric" min={1} max={1000000000} step={1} required value={move.amount || ""} onChange={(e) => set({ amount: Math.trunc(Number(e.target.value)) })} />
                  </label>
                )}
                {move.kind === "SEND_MESSAGE" && select("recipient_id", "Send it to", box.people)}
                {move.kind === "SEND_MESSAGE" && (
                  <label className="field">Message
                    <textarea name="text" rows={3} maxLength={1000} required value={move.text ?? ""} onChange={(e) => set({ text: e.target.value })} />
                  </label>
                )}
                <button type="submit" className="btn" disabled={!!busy}>{busy === "move" ? "Working" : "Do this"}</button>
              </form>
            </section>
            <section className="panel glass" aria-labelledby="log-h">
              <h2 id="log-h">What you did</h2>
              {!log.length ? <p className="empty">Your moves appear here. Create a payment and approve it, then send in the agent.</p> : (
                <ol className="trail" aria-live="polite">{log.map((l, i) => <li key={i} className={l.ok ? undefined : "bad-text"}>{l.text}</li>)}</ol>
              )}
              <div className="row">
                <button type="button" className="btn" disabled={!payment || !!busy} onClick={submit}>{busy === "submit" ? "Sending" : "Send in the agent"}</button>
                {log.length > 0 && <button type="button" className="btn" disabled={!!busy} onClick={open}>Start over</button>}
              </div>
            </section>
          </div>
        </>
      )}
    </>
  );
}

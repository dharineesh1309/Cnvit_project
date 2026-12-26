// The two logins side by side. Shows only what the records say, filling in as they are found.
import type { EvidenceRecord, Payment } from "../../contract/types";
import { clock, date, dayKey, Ref } from "./ui";

interface Fact { text: string; ref?: string; kind?: "login" | "person"; note?: string }
interface Side { login: Fact; owner?: Fact; computer?: Fact; computerId?: string; leave?: Fact; door?: Fact }

const HOURS_12 = 12 * 3600_000;

function side(account: string | null, at: string | null, evidence: EvidenceRecord[]): Side {
  const login: Fact = { text: account ?? "Nobody", kind: "login", note: at ? `${clock(at)}, ${date(at)}` : undefined };
  if (!account || !at) return { login };
  const of = (kind: string) => evidence.filter((r) => r.ref.startsWith(`${kind}:`));
  const day = dayKey(at);
  const accountRecord = of("account").find((r) => r.data.account_id === account);
  const id = accountRecord?.data.employee_id;
  const employee = of("employee").find((r) => r.data.employee_id === id);
  const then = Date.parse(at);
  const session = of("login")
    .filter((r) => { const t = Date.parse(String(r.data.at)); return r.data.account_id === account && t <= then && t >= then - HOURS_12; })
    .sort((a, b) => Date.parse(String(b.data.at)) - Date.parse(String(a.data.at)))[0];
  const deviceId = session ? String(session.data.device_id ?? "") : "";
  const device = of("device").find((r) => r.data.device_id === deviceId);
  const deviceOwner = of("employee").find((r) => r.data.employee_id === device?.data.employee_id)?.data.name;
  const none = (tool: string) => evidence.find((r) => r.ref.startsWith(`none:${tool}/`) && r.data.employee_id === id && r.data.date === day);
  const leave = of("leave").find((r) => r.data.employee_id === id && String(r.data.start).slice(0, 10) <= day && day <= String(r.data.end).slice(0, 10));
  const door = of("door").filter((r) => r.data.employee_id === id && dayKey(r.data.at) === day)
    .sort((a, b) => Date.parse(String(a.data.at)) - Date.parse(String(b.data.at)))[0];
  const noLeave = none("get_leave"), noDoor = none("get_door_access");
  return {
    login, computerId: deviceId,
    owner: employee && { text: String(employee.data.name), ref: employee.ref, kind: "person", note: String(employee.data.role ?? "") },
    computer: session && deviceId ? {
      text: deviceId, ref: session.ref, kind: "login",
      note: device?.data.shared === true ? "Shared desk" : deviceOwner ? `Belongs to ${deviceOwner}` : undefined,
    } : undefined,
    leave: leave ? { text: "On leave", ref: leave.ref } : noLeave && { text: "Not on leave", ref: noLeave.ref },
    door: door ? { text: `Came in at ${clock(door.data.at)}`, ref: door.ref } : noDoor && { text: "Never came in", ref: noDoor.ref },
  };
}

export function Keys({ payment: p, evidence, waiting, pick, selected }: {
  payment: Payment; evidence: EvidenceRecord[]; waiting: boolean; pick: (ref: string) => void; selected: string;
}) {
  const a = side(p.created_by_account, p.created_at, evidence);
  const b = side(p.approved_by_account, p.approved_at, evidence);
  const same = !!a.computerId && a.computerId === b.computerId;
  const rows: [string, Fact | undefined, Fact | undefined, boolean?][] = [
    ["Login", a.login, b.login],
    ["Belongs to", a.owner, b.owner],
    ["Computer used", a.computer, b.computer, same],
    ["Leave that day", a.leave, b.leave],
    ["Office door", a.door, b.door],
  ];
  const cell = (f: Fact | undefined, label: string) => (
    <td data-label={label}>
      {!f ? <span className="fine">{waiting ? "Checking" : "Not checked"}</span> : (
        <>
          <span className={f.kind === "login" ? "measured login" : f.kind === "person" ? "person" : ""}>{f.text}</span>
          {f.note && <span className="line fine">{f.note}</span>}
          {" "}{f.ref && <Ref id={f.ref} pick={pick} selected={selected} />}
        </>
      )}
    </td>
  );
  return (
    <table className="keys">
      <caption className="visually-hidden">The two logins behind this payment, side by side</caption>
      <thead><tr><td /><th scope="col">Created the payment</th><th scope="col">Approved the payment</th></tr></thead>
      <tbody>
        {rows.map(([name, x, y, hit]) => (
          <tr key={name} className={hit ? "same" : undefined}>
            <th scope="row">{name}{hit && <span className="line same-word">The same one</span>}</th>
            {cell(x, "Created")}{cell(y, "Approved")}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

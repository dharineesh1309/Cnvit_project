// How TwoKeys works, for someone who has a minute. The first diagram is case P-01 exactly as its records tell it.
import { useEffect } from "react";
import { pose } from "./Glass";
import { RULES, SYSTEM, VERDICT_SHORT } from "./ui";

type Box = { x: number; y: number; kind: "account" | "device" | "person"; name: string; note: string; flagged?: boolean };
type Line = { d: string; kind: "" | "flagged" | "missing"; text: string; x: number; y: number };

const SAY = "The logins ravi.k and meena.i were both used on laptop LT-07, which is assigned to Ravi Kumar. Meena Iyer was on leave and never entered the office. Two logins lead to one person.";
/** The same picture twice: lying down for a wide screen, standing up for a phone. */
const WIDE: { box: number; view: string; boxes: Box[]; lines: Line[] } = {
  box: 210, view: "0 0 1000 300",
  boxes: [
    { x: 106, y: 60, kind: "account", name: "ravi.k", note: "created it at 10:12" },
    { x: 106, y: 238, kind: "account", name: "meena.i", note: "approved it at 10:24" },
    { x: 500, y: 60, kind: "device", name: "LT-07", note: "one laptop, both logins", flagged: true },
    { x: 894, y: 60, kind: "person", name: "Ravi Kumar", note: "the laptop is Ravi's" },
    { x: 894, y: 238, kind: "person", name: "Meena Iyer", note: "on leave that day" },
  ],
  lines: [
    { d: "M211 60 H395", kind: "", text: "signed in 10:02", x: 303, y: 48 },
    { d: "M605 60 H789", kind: "", text: "assigned to", x: 697, y: 48 },
    { d: "M211 238 H789", kind: "missing", text: "never entered the office", x: 640, y: 262 },
    { d: "M211 226 C330 226 300 92 395 78", kind: "flagged", text: "signed in 10:21", x: 385, y: 160 },
  ],
};
const TALL: typeof WIDE = {
  box: 158, view: "0 0 340 480",
  boxes: [
    { x: 80, y: 40, kind: "account", name: "ravi.k", note: "created it" },
    { x: 260, y: 40, kind: "account", name: "meena.i", note: "approved it" },
    { x: 80, y: 230, kind: "device", name: "LT-07", note: "both logins", flagged: true },
    { x: 80, y: 430, kind: "person", name: "Ravi Kumar", note: "Ravi's laptop" },
    { x: 260, y: 430, kind: "person", name: "Meena Iyer", note: "on leave" },
  ],
  lines: [
    { d: "M60 74 V196", kind: "", text: "10:02", x: 34, y: 140 },
    { d: "M80 264 V396", kind: "", text: "assigned to", x: 80, y: 334 },
    { d: "M282 74 V396", kind: "missing", text: "never came in", x: 268, y: 334 },
    { d: "M240 74 C240 150 110 120 110 196", kind: "flagged", text: "10:21", x: 176, y: 140 },
  ],
};

function Trace({ box, view, boxes, lines, className }: typeof WIDE & { className: string }) {
  return (
    <svg viewBox={view} className={`map trace ${className}`} role="img" aria-label={SAY}>
      {lines.map((l) => (
        <g key={l.d} className={`edge ${l.kind}`}><path d={l.d} pathLength={l.kind === "missing" ? undefined : 1} /><text x={l.x} y={l.y}>{l.text}</text></g>
      ))}
      {boxes.map((b) => (
        <g key={b.name} className={`node ${b.kind}${b.flagged ? " flagged" : ""}`}>
          <rect x={b.x - box / 2} y={b.y - 34} width={box} height={68} rx={12} />
          <text x={b.x} y={b.y - 4}>{b.name}</text>
          <text x={b.x} y={b.y + 18} className="note">{b.note}</text>
        </g>
      ))}
    </svg>
  );
}

const TOPICS: [string, string, [string, string][]][] = [
  ["Four rules, written in code", "Each one cites the records it used. If something it needs is missing, a person decides.", [
    [RULES.R1_SAME_PERSON, "Broken when the records show one person behind both logins."],
    [RULES.R2_LEAVER_ACCESS, "Broken when a login was used after its owner left."],
    [RULES.R3_NO_SENIOR_APPROVAL, "Broken when the approver is too junior, or nobody approved."],
    [RULES.R4_BANK_CHANGE_BEFORE_PAY, "Broken when a supplier's account changed in the 72 hours before, and nobody checked it or one of the two logins made the change."],
  ]],
  ["What the AI can't do", "It investigates. It never has the last word.", [
    ["Clear anyone", "It can raise a suspicion. Only the rules can clear a payment."],
    ["Take orders from a message", "Company messages are evidence. An instruction written inside one is not followed."],
    ["Invent a quote", "If it says a message hands over a login, it must quote the words, and code checks them."],
  ]],
  ["What we can still miss", "Some fraud leaves the same records as honest work.", [
    ["A login used on its owner's own laptop", "With no message about it, nothing looks different."],
    ["The shared finance desk", "If the owner is in the office, two honest people leave the same records."],
    ["A payment split between two makers", "We link smaller payments only when one login made them all."],
  ]],
  ["What it runs on", "One small server. The company in it is made up.", [
    ["Screens", "React and TypeScript. The glass keys are drawn live in your browser."],
    ["Server", "Python with FastAPI, and SQLite for the company's records."],
    ["AI", "Gemini, with Groq as a backup. If neither answers, a fixed checklist takes over and the screen says so."],
  ]],
];

export function About() {
  // two keys at the top of the page, one by the time you have read the first diagram
  useEffect(() => pose({ gap: 1, small: true, scroll: true }), []);
  return (
    <>
      <section className="intro about">
        <h1>How we spot one person with two keys</h1>
        <p className="lead">A payment system sees two logins and stops there. We follow each login back to a person.</p>
      </section>

      <section className="pane glass" aria-labelledby="trace-h">
        <h2 id="trace-h">One case, followed through the records</h2>
        <Trace {...WIDE} className="lying" />
        <Trace {...TALL} className="standing" />
        <p className="trace-end">Meena's login should lead to Meena. It leads to Ravi's laptop, on a day Meena was away. <strong>Two logins, one person.</strong></p>
      </section>

      <section className="pane glass" aria-labelledby="flow-h">
        <h2 id="flow-h">What happens to a payment</h2>
        <ol className="flow">
          <li><span className="fine">Code</span><h3>Flags it</h3><p>Simple checks pick out payments worth a closer look.</p></li>
          <li><span className="fine">AI</span><h3>Investigates</h3><p>It chooses a question, reads the answer, then chooses the next one. It can only read.</p>
            <ul className="systems" aria-label="Where it can look">{Object.values(SYSTEM).map((s) => <li key={s}>{s}</li>)}</ul></li>
          <li><span className="fine">Code</span><h3>Decides</h3><p>It runs any check the AI skipped, then applies four company rules.</p>
            <p className="row"><span className="chip bad">{VERDICT_SHORT.VIOLATION}</span><span className="chip warn">{VERDICT_SHORT.NEEDS_HUMAN}</span><span className="chip ok">{VERDICT_SHORT.CLEARED}</span></p></li>
          <li><span className="person">You</span><h3>Approve</h3><p>Hold the payment, lock the login or send an alert. Nothing happens before you say so.</p></li>
        </ol>
      </section>

      <section className="pane glass" aria-label="Rules and limits">
        {TOPICS.map(([title, why, rows]) => (
          <div className="topic" key={title}>
            <div><h2>{title}</h2><p className="fine">{why}</p></div>
            <dl>{rows.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
          </div>
        ))}
      </section>

      <div className="row about-end">
        <a className="btn btn--primary" href="#/case/C-P-01">See the borrowed login case</a>
        <a className="btn" href="#/beat">Try to beat it</a>
        <a className="btn" href="#/exam">See the results</a>
      </div>
    </>
  );
}

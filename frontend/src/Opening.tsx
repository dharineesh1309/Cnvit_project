import { useEffect, useRef } from "react";

const SEEN = "twokeys-gold-opening-v1";
export function showOpening() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
  try { return !sessionStorage.getItem(SEEN); } catch { return true; }
}

function GoldKey({ id }: { id: string }) {
  return <svg viewBox="0 0 120 320" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id={id} x1="20" y1="0" x2="100" y2="45" gradientUnits="userSpaceOnUse" spreadMethod="reflect">
        <stop stopColor="#6a451b" /><stop offset=".27" stopColor="#bd9149" />
        <stop offset=".48" stopColor="#fff0bd" /><stop offset=".58" stopColor="#dcb86b" /><stop offset="1" stopColor="#78501d" />
      </linearGradient>
    </defs>
    <g stroke="#42290d" strokeWidth="18" transform="translate(3 4)">
      <circle cx="52" cy="53" r="35" /><path d="M52 88V290M52 221H87V237M52 266H94V286" strokeLinejoin="round" />
    </g>
    <g stroke={`url(#${id})`} strokeWidth="14">
      <circle cx="52" cy="53" r="35" /><path d="M52 88V290M52 221H87V237M52 266H94V286" strokeLinejoin="round" />
    </g>
    <circle cx="52" cy="53" r="25" stroke="#ffe6a0" strokeOpacity=".5" />
    <path d="M48 98V283" stroke="#fff0bc" strokeOpacity=".6" strokeWidth="2" />
  </svg>;
}

export function Opening({ finish }: { finish: () => void }) {
  const skip = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const done = () => {
      try { sessionStorage.setItem(SEEN, "1"); } catch { /* Storage is optional. */ }
      finish();
    };
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") done();
      if (event.key === "Tab") { event.preventDefault(); skip.current?.focus(); }
    };
    const motion = () => { if (reduced.matches) done(); };
    const timer = window.setTimeout(done, 4800);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    skip.current?.focus({ preventScroll: true });
    document.addEventListener("keydown", key);
    reduced.addEventListener("change", motion);
    motion();
    return () => {
      clearTimeout(timer); document.body.style.overflow = previous;
      document.removeEventListener("keydown", key); reduced.removeEventListener("change", motion);
    };
  }, [finish]);
  const dismiss = () => {
    try { sessionStorage.setItem(SEEN, "1"); } catch { /* Storage is optional. */ }
    finish();
  };
  return <div className="opening" role="dialog" aria-modal="true" aria-label="TwoKeys opening animation">
    <div className="opening-scene" aria-hidden="true">
      <div className="opening-light" />
      <div className="key-fall key-fall-a"><div className="key-trail" /><GoldKey id="opening-gold-a" /></div>
      <div className="key-fall key-fall-b"><div className="key-trail" /><GoldKey id="opening-gold-b" /></div>
      <div className="gold-dust">{Array.from({ length: 20 }, (_, i) => <i key={i} style={{ left: `${25 + (i * 17) % 50}%`, top: `${15 + (i * 13) % 55}%`, animationDelay: `${i * 90}ms` }} />)}</div>
      <div className="water-rings"><i /><i /><i /></div>
      <div className="opening-wordmark"><span>TwoKeys</span><p>Two logins. One truth.</p></div>
    </div>
    <button ref={skip} className="opening-skip" onClick={dismiss}>Skip intro <span aria-hidden="true">↗</span></button>
  </div>;
}

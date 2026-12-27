import { useCallback, useEffect, useState } from "react";
import { Opening, showOpening } from "./Opening";
import { About } from "./About";
import { Beat } from "./Beat";
import { CaseView } from "./CaseView";
import { Cases } from "./Cases";
import { Exam } from "./Exam";
import { Glass } from "./Glass";

/** Address, name, and a shorter name for a phone. */
const TABS = [["", "Cases"], ["beat", "Try to beat it", "Try it"], ["exam", "Results"], ["about", "About"]] as const;

/** The address after "#/" is the screen, so refresh, back and shared links all work. */
function useRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, "").split("/").map((part) => {
    try { return decodeURIComponent(part); } catch { return part; } // a mangled link still opens
  });
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const change = () => {
      setRoute(read());
      window.scrollTo(0, 0);
      document.querySelector<HTMLElement>("main")?.focus();
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  return route;
}

export function App() {
  const [opening, setOpening] = useState(showOpening);
  const finishOpening = useCallback(() => {
    setOpening(false);
    requestAnimationFrame(() => document.querySelector<HTMLElement>("main")?.focus({ preventScroll: true }));
  }, []);
  const [screen, id] = useRoute();
  useEffect(() => {
    if (!opening) document.querySelector<HTMLElement>("main")?.focus({ preventScroll: true });
  }, [screen, id, opening]);
  const tab = screen === "case" ? "" : screen;
  return (
    <>
      {opening && <Opening finish={finishOpening} />}
      <Glass />
      <div className="app-shell" inert={opening}>
      <header className="container bar">
        <div className="bar-in glass">
          <a className="mark" href="#/" aria-label="TwoKeys home">TwoKeys</a>
          <nav aria-label="Main">
            {TABS.map(([to, label, short]) => (
              <a key={to} href={`#/${to}`} aria-current={tab === to ? "page" : undefined}>{short ? <><span className="long">{label}</span><span className="short">{short}</span></> : label}</a>
            ))}
          </nav>
          <p className="fine bar-note">All people and payments are made up</p>
        </div>
      </header>
      <main key={`${screen}/${id ?? ""}`} className={opening ? "container" : "container page-enter"} tabIndex={-1}>
        {screen === "case" && id ? <CaseView key={id} id={id} />
          : screen === "beat" ? <Beat />
          : screen === "exam" ? <Exam />
          : screen === "about" ? <About />
          : <Cases />}
      </main>
      <footer className="container gold-footer"><span>TwoKeys / Evidence before action</span><button onClick={() => setOpening(true)}>Replay opening <span aria-hidden="true">↗</span></button></footer>
      </div>
    </>
  );
}

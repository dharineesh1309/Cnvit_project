import { useCallback, useEffect, useRef, useState } from "react";
import type { StepEvent } from "../../contract/types";
import { api, watchRun } from "./api";
import { message } from "./ui";

/** Follows one investigation. Events are shown at a readable pace, because a recorded run arrives all at once. */
export function useRun(caseId: string) {
  const [events, setEvents] = useState<StepEvent[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const queue = useRef<StepEvent[]>([]);
  const timer = useRef(0);
  const stop = useRef<() => void>(() => {});
  const turn = useRef(0); // only the latest start() may touch the screen

  const show = useCallback((batch: StepEvent[]) => {
    if (!batch.length) return;
    setEvents((all) => [...all, ...batch]);
    if (batch[batch.length - 1].type === "done") setRunning(false);
  }, []);
  const next = useCallback(() => {
    const e = queue.current.shift();
    timer.current = 0;
    if (!e) return;
    show([e]);
    if (queue.current.length) timer.current = window.setTimeout(next, e.type === "tool_result" || e.type === "thought" ? 420 : 160);
  }, [show]);
  const halt = useCallback(() => {
    turn.current++;
    stop.current();
    window.clearTimeout(timer.current);
    timer.current = 0;
    queue.current = [];
  }, []);
  useEffect(() => halt, [halt]);

  const start = useCallback(async () => {
    halt();
    const mine = turn.current;
    setEvents([]);
    setError("");
    setRunning(true);
    const lost = (text: string) => {
      if (mine !== turn.current) return;
      halt();
      setRunning(false);
      setError(text);
    };
    try {
      const { run_id } = await api.investigate(caseId);
      if (mine !== turn.current) return;
      stop.current = watchRun(run_id, (e) => {
        queue.current.push(e);
        if (!timer.current) timer.current = window.setTimeout(next, 0);
      }, () => lost("The connection to the investigation was lost. Nothing was decided."));
    } catch (e) {
      lost(message(e));
    }
  }, [caseId, halt, next]);

  const skip = useCallback(() => {
    window.clearTimeout(timer.current);
    timer.current = 0;
    show(queue.current.splice(0));
  }, [show]);

  return { events, running, error, start, skip };
}

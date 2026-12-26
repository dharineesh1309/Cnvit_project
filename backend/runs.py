"""Investigations in progress. One run per case: starting again or reconnecting replays the same run."""
from __future__ import annotations

import threading
import uuid
from typing import Callable, Iterator

from contract.models import Case, StepEvent


class Run:
    def __init__(self, run_id: str):
        self.run_id, self.events, self.over = run_id, [], False
        self.changed = threading.Condition()

    def work(self, events: Iterator[StepEvent], on_done: Callable[[Case], None]) -> None:
        try:
            for e in events:
                if e.type == "done":
                    on_done(e.case)                       # the case must be ready before the screen asks for it
                with self.changed:
                    self.events.append(e)
                    self.changed.notify_all()
        finally:
            with self.changed:
                self.over = True
                self.changed.notify_all()

    def stream(self) -> Iterator[StepEvent | None]:
        """Every event from the start, then new ones as they happen. None is a keep-alive."""
        i = 0
        while True:
            with self.changed:
                if i >= len(self.events) and not self.over:
                    self.changed.wait(timeout=10)
                batch, over = self.events[i:], self.over
            if not batch and not over:
                yield None
            yield from batch
            i += len(batch)
            if over and i >= len(self.events):
                return


class Runs:
    # ponytail: in memory, one process. Runs and cases are lost on restart; use SQLite if we ever need two workers.
    def __init__(self):
        self.by_id: dict[str, Run] = {}
        self.by_case: dict[str, Run] = {}
        self.lock = threading.Lock()

    def start(self, case_id: str, events: Callable[[], Iterator[StepEvent]], on_done: Callable[[Case], None]) -> Run:
        with self.lock:
            if case_id in self.by_case:
                return self.by_case[case_id]
            run = Run(uuid.uuid4().hex[:12])
            self.by_id[run.run_id] = self.by_case[case_id] = run
        threading.Thread(target=run.work, args=(events(), on_done), daemon=True).start()
        return run

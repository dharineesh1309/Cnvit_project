"""Investigations in progress. One run per case: reconnecting or starting again never costs a second run.

Watching a run that already finished is a recording, so those events are labelled `recorded`.
"""
from __future__ import annotations

import asyncio
import threading
import uuid
from typing import AsyncIterator, Callable, Iterator

from contract.models import Case, StepEvent

KEEP = 1000                                              # finished runs remembered for reconnecting


class Run:
    def __init__(self, events: list[StepEvent] | None = None):
        self.run_id = uuid.uuid4().hex[:12]
        self.events: list[StepEvent] = events or []
        self.over = events is not None

    def work(self, events: Iterator[StepEvent], on_done: Callable[[Case], None]) -> None:
        try:
            for e in events:
                if e.type == "done":
                    on_done(e.case)                       # the case must be ready before the screen asks for it
                self.events.append(e)
        finally:
            self.over = True

    async def stream(self) -> AsyncIterator[StepEvent | None]:
        """Every event from the start, then new ones as they happen. None is a keep-alive.
        Async on purpose: a waiting viewer must not hold one of the server's few threads."""
        i, quiet = 0, 0
        while True:
            over = self.over                             # read before the events, so the last ones are never missed
            batch = self.events[i:]
            for e in batch:
                yield e
            i += len(batch)
            if over:
                return
            quiet = 0 if batch else quiet + 1
            if quiet and quiet % 100 == 0:               # about every 10 seconds
                yield None
            await asyncio.sleep(0.1)


class Runs:
    # ponytail: in memory, one process. Runs and cases are lost on restart; use SQLite if we ever need two workers.
    def __init__(self):
        self.by_id: dict[str, Run] = {}
        self.by_case: dict[str, Run] = {}
        self.lock = threading.Lock()

    def start(self, case_id: str, events: Callable[[], Iterator[StepEvent]], on_done: Callable[[Case], None],
              again: Callable[[], bool] = lambda: False) -> Run:
        """again(): may a finished run that had no AI be replaced by a new one now?"""
        with self.lock:
            old = self.by_case.get(case_id)
            if old and not old.over:
                return old
            if old and not (old.events[-1].source == "recorded" and again()):
                return self._remember(Run([e.model_copy(update={"source": "recorded"}) for e in old.events]))
            run = self.by_case[case_id] = self._remember(Run())
        threading.Thread(target=run.work, args=(events(), on_done), daemon=True).start()
        return run

    def _remember(self, run: Run) -> Run:
        self.by_id[run.run_id] = run
        if len(self.by_id) > KEEP:
            for old_id in [i for i, r in self.by_id.items() if r.over][:len(self.by_id) - KEEP]:
                del self.by_id[old_id]
        return run

    def forget(self, case_ids: list[str]) -> None:
        with self.lock:
            for c in case_ids:
                self.by_case.pop(c, None)

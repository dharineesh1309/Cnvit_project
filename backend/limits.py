"""Keeps the public demo alive: fair shares per visitor, and a cap on what the AI may cost in a day.

Running out of AI never locks anyone out. The investigation still runs on the fixed checklist and says so.
Change a number with an environment variable of the same name. Counts are in memory and start again on restart.
"""
from __future__ import annotations

import os
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Iterator

from backend import llm, service
from backend.llm import Ask, Brain, LLMError
from contract.models import StepEvent


def setting(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


AI_CALLS_PER_DAY = setting("AI_CALLS_PER_DAY", 400)      # the provider may stop us earlier: that is handled too
AI_RUNS_AT_ONCE = setting("AI_RUNS_AT_ONCE", 3)          # a run is 3-6 calls and free Gemini allows 15 a minute
SLOT_WAIT = 20                                           # seconds to wait for one of those places
# what: (how many, in how many seconds), per visitor. Generous, because a room of judges may share one address.
PER_VISITOR = {"ai run": (setting("AI_RUNS_PER_VISITOR", 15), 600), "run": (60, 600), "sandbox": (20, 600), "step": (200, 600)}
ALERTS_PER_HOUR = setting("ALERTS_PER_HOUR", 20)         # real Slack or email messages, for the whole app


class Window:
    """At most n events per key in the last s seconds."""

    def __init__(self):
        self.seen: dict[tuple, deque] = {}
        self.lock = threading.Lock()

    def allow(self, what: str, who: str, n: int, seconds: int) -> bool:
        now = time.monotonic()
        with self.lock:
            if len(self.seen) > 5000:                    # made-up addresses must not fill the memory
                self.seen = {k: q for k, q in self.seen.items() if q and now - q[-1] < 3600}
                if len(self.seen) > 5000:
                    if (what, who) not in self.seen:
                        return False  # Preserve active counters when the key space is full.
            q = self.seen.setdefault((what, who), deque())
            while q and now - q[0] >= seconds:
                q.popleft()
            if len(q) >= n:
                return False
            q.append(now)
            return True


class Budget:
    """AI calls today. The day turns over at midnight Pacific standard time, close to when Gemini's quota does."""

    def __init__(self, per_day: int):
        self.per_day, self.day, self.used, self.lock = per_day, None, 0, threading.Lock()

    def left(self) -> int:
        today = datetime.now(timezone(timedelta(hours=-8))).date()
        if today != self.day:
            self.day, self.used = today, 0
        return self.per_day - self.used

    def meter(self, ask: Ask) -> Ask:
        def metered(system: str, user: str, schema: dict) -> dict:
            with self.lock:
                if self.left() <= 0:
                    raise LLMError("today's AI allowance is used up")
                self.used += 1
            return ask(system, user, schema)
        return metered


class Limits:
    def __init__(self):
        self.window, self.budget = Window(), Budget(AI_CALLS_PER_DAY)
        self.global_window = Window()
        self.slots = threading.BoundedSemaphore(AI_RUNS_AT_ONCE)

    def allow(self, what: str, visitor: str) -> bool:
        # A fixed global key cannot be rotated by spoofing visitor addresses.
        global_caps = {"ai run": 100, "run": 300, "sandbox": 60, "step": 1000}
        return (self.global_window.allow(what, "everyone", global_caps[what], 600)
                and self.window.allow(what, visitor, *PER_VISITOR[what]))

    def allow_alert(self) -> bool:
        return self.window.allow("alert", "everyone", ALERTS_PER_HOUR, 3600)

    def ai_ready(self) -> bool:
        return bool(llm.available()) and self.budget.left() > 0

    def investigate(self, payment_id: str, sandbox_id: str | None, visitor: str) -> Iterator[StepEvent]:
        """service.run_events, with AI if there is some to spare."""
        why, slot = "", False
        if not llm.available():
            why = "No AI is connected"
        elif self.budget.left() <= 0:
            why = "Today's AI allowance is used up"
        elif not self.allow("ai run", visitor):
            why = "You have used your share of AI investigations for the next few minutes"
        elif not (slot := self.slots.acquire(timeout=SLOT_WAIT)):
            why = "The AI is busy with other investigations"
        try:
            brain = Brain([] if why else [self.budget.meter(p) for p in llm.available()])
            yield from service.run_events(payment_id, sandbox_id, brain=brain,
                                          notice=why and f"{why}. Running the fixed checklist instead.")
        finally:
            if slot:
                self.slots.release()

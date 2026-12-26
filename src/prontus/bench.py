"""Time the engine itself on a pretend Mac. No model, no permissions, nothing real is touched.

These numbers are Prontus's own overhead, not end-to-end speed on a real app. `prontus doctor` measures your Mac.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable, Iterator

from prontus.backends.sim import SimApp, SimBackend
from prontus.engine import Engine
from prontus.planners.base import Ask, End
from prontus.recall import Recall
from prontus.types import Step

MODEL_FIRST, MODEL_STEP = 0.6, 0.15  # stand-in waits, chosen by hand, not measured from any model


class StandIn:
    """Writes a fixed plan at a fixed pace, like a streaming model."""

    name = "stand-in"

    def __init__(self, steps: list[Step]):
        self._steps = steps

    def plan(self, ask: Ask) -> Iterator[Step | End]:
        time.sleep(MODEL_FIRST)
        for step in self._steps:
            yield step
            time.sleep(MODEL_STEP)
        yield End("done")

    def warm(self) -> None: ...
    def close(self) -> None: ...


def world(size: int = 150) -> SimBackend:
    notes = SimApp("Notes", [("button", "New Note"), ("field", "Search"), ("field", "Body"), ("button", "Share")])
    editor = SimApp("Editor", [("button", "Save"), ("button", "Export"), ("field", "Title")]
                    + [("text", f"Line {i}") for i in range(size)])
    return SimBackend([editor, notes])


def timed(name: str, tier: str, make: Callable[[], Engine], request: str, runs: int) -> None:
    first, total = [], []
    for _ in range(runs):
        result = make().run(request)
        if not result.ok or result.tier != tier:
            raise SystemExit(f"{name}: expected {tier}, got {result.tier}: {result.message}")
        first.append(result.ms_first_action)
        total.append(result.ms_total)
    print(f"{name:<44}{tier:<9}{statistics.median(first):>9.1f} ms{statistics.median(total):>9.1f} ms")


def main(runs: int = 15) -> int:
    print("Engine overhead on a pretend Mac (median). Planner waits are stand-ins, not a real model.\n")
    print(f"{'request':<44}{'tier':<9}{'first step':>12}{'finished':>12}")
    timed("scroll down", "reflex", lambda: Engine(world()), "scroll down", runs)
    timed("click Save", "reflex", lambda: Engine(world()), "click save", runs)
    timed("open Notes and type hello", "reflex", lambda: Engine(world()), "open notes and type hello", runs)
    plan = [Step("click", label="Title", role="field"), Step("type", text="Budget"), Step("click", label="Export", role="button")]
    hard = "name this file Budget then get it ready to export for me as usual"
    timed("three steps, planned", "planner", lambda: Engine(world(), StandIn(plan)), hard, 5)
    store = Recall(":memory:")
    asked = "name the file Budget and get the export ready as usual"
    Engine(world(), StandIn(plan), store).run(asked)
    timed("the same three steps, second time", "recall", lambda: Engine(world(), None, store), asked, runs)
    return 0

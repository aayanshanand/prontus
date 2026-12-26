"""Begins before the owner has finished.

People stop for half a second before anyone can be sure that they are done. That pause is used: the window is read, and once the
words are known the model starts on them. Nothing is carried out until the request is really over. If it turns out to be another
request, what was thought is thrown away.
"""

from __future__ import annotations

import queue
import re
import threading
import time
from collections.abc import Callable, Iterator

from prontus.planners.base import Ask
from prontus.types import Snapshot

FRESH = 4.0  # seconds a look at the window stays good; every control is checked again before it is touched
TRIES = 2    # thoughts for one request, because each one is a paid or a counted call


def key(request: str) -> str:
    """The words alone. The two ears write "Goa ke hotels dikhao" with and without a full stop."""
    return " ".join(re.findall(r"[^\W_]+", request.casefold()))


class Ahead:
    def __init__(self, look: Callable[[], Snapshot], before: Ahead | None = None):
        self.at, self.snap, self.ask, self.began = time.monotonic(), None, None, 0.0
        self._ready, self._made, self._box, self._look = threading.Event(), threading.Event(), queue.Queue(), look
        # Somebody who stops to think five times in one long request must not cost five guesses.
        self._tries = before._tries if before and not before._used and self.at - before.at < 20 else 0
        self._words, self.over = "", False
        threading.Thread(target=self._see, daemon=True, name="looking ahead").start()

    def _see(self) -> None:
        try:
            self.snap = self._look()
        except Exception:  # no permission, or a password manager; the usual way says so
            pass
        self._ready.set()

    @property
    def old(self) -> bool:
        """Time for a new look. With a thought under way the look it is about is kept as long as it is any good."""
        return self.over or time.monotonic() - self.at > (FRESH if self._words else 1.2)

    def view(self, glance: Snapshot) -> Snapshot | None:
        """What was read during the pause, if the same window is still in front."""
        if self.over or time.monotonic() - self.at > FRESH:
            return None
        self._ready.wait(3)
        seen = self.snap
        same = seen is not None and (seen.app, seen.title, seen.dialog) == (glance.app, glance.title, glance.dialog)
        return seen if same else None

    def think(self, request: str, make: Callable[[str, Snapshot], Ask | None], plan: Callable[[Ask], Iterator],
              cancel: Callable[[], None]) -> None:
        """Start on this request, unless it is under way. `make` gives the question for the model, or None if none is needed."""
        words = key(request)
        if self.over or not words or words == self._words or self._tries >= TRIES:
            return
        if self.ask is not None:
            cancel()
        self._words, self.ask, self._box, self._tries = words, None, queue.Queue(), self._tries + 1
        self._made = threading.Event()

        def work(box: queue.Queue = self._box, made: threading.Event = self._made) -> None:
            self._ready.wait(5)
            try:
                try:
                    ask = make(request, self.snap) if self.snap is not None else None
                    if ask is None or self.over or box is not self._box:
                        return
                    self.began, self.ask = time.monotonic(), ask
                finally:
                    made.set()
                for item in plan(ask):
                    box.put(item)
                    if self.over and not self._used or box is not self._box:
                        return
                box.put(None)
            except Exception as e:  # handed to whoever reads it, just as if it had been asked now
                box.put(e)

        threading.Thread(target=work, daemon=True, name="thinking ahead").start()

    _used = False

    def take(self, request: str, snap: Snapshot, hard: bool, earlier: list, goal: list[str]) -> Ask | None:
        """The question that is being thought about, if it is the one to ask now."""
        if self._words == key(request) and not self.over:
            self._made.wait(2)  # it is just being put together
        ask = self.ask
        asks_same = ask is not None and (ask.hard, ask.earlier, ask.goal) == (hard, earlier, goal)
        if self.over or not asks_same or ask.snap is not snap or key(request) != self._words:
            return None
        self._used = self.over = True
        return ask

    def items(self) -> Iterator:
        box = self._box
        while (item := box.get()) is not None:
            if isinstance(item, Exception):
                raise item
            yield item

    def drop(self, cancel: Callable[[], None]) -> None:
        if not self.over:
            self.over = True
            if self.ask is not None:
                cancel()

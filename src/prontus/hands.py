# ruff: noqa: E501
"""What an outside model may do on this Mac: look, act, or give one plain command. The MCP server and the live mode both go through
here, so both pass the same gate: what sends, deletes, pays or publishes asks the owner, and the model cannot answer for them."""

from __future__ import annotations

import base64
import json
import re
from typing import Any

from rapidfuzz import fuzz

from prontus import safety
from prontus.backends.base import ActionFailed
from prontus.engine import NOT_PLAIN, Declined, Engine
from prontus.planners.base import Ask, PlannerError, render, to_step
from prontus.types import Snapshot


class Hands:
    def __init__(self, engine: Engine):
        self.engine, self._snap = engine, None

    def see(self, about: str) -> str:
        self._snap = snap = self.engine.look()
        return render(Ask(about, snap), limit=160).split("\n", 1)[1]

    def look(self, about: str = "", words: bool = False) -> str:
        """`words` adds what is written in the picture, for windows whose controls have no names."""
        try:
            told = self.see(about)
        except Declined as e:
            return f"Error: {e}"
        except ActionFailed as e:
            told = f"There is no list of controls: {e}"
        seen, read = getattr(self.engine.backend, "seen", None), getattr(self.engine.backend, "words_in", None)
        if words and seen and read and (self._snap is None or sum(bool(e.label) for e in self._snap.elements) < 25):
            try:
                found = [w for w in read(seen()[0]) if json.dumps(w, ensure_ascii=False)[1:-1] not in told]
                told += f"\nAlso written there, from top to bottom: {' | '.join(found)[:3000]}" if found else ""
            except ActionFailed:
                pass
        return told

    def do(self, command: str) -> str:
        result = self.engine.run(command, use_planner=False, trusted=False)
        return "Not a plain command. Use look, then act." if result.message == NOT_PLAIN else report(result)

    def job(self, request: str, said: list[str] = ()) -> str:
        """A whole job for the planner. What the owner said themselves vouches for it as always; what a model made of it does not."""
        words = " ".join(said[-3:]).lower()
        grave = {m.lower() for p in (safety._MONEY, safety._GONE, safety._OUT) for m in re.findall(p, request) if isinstance(m, str) and m}
        own = bool(words) and max(fuzz.token_sort_ratio(request.lower(), w.lower()) for w in [*said[-3:], words]) >= 60 and all(g in words for g in grave)
        result = self.engine.run(request, trusted=own)
        return report(result)

    def act(self, steps: list[dict[str, Any]], goal: str = "", picture: tuple[bytes, float, tuple[float, float]] | None = None, said: str = "") -> str:
        """`picture` is what the model saw last, if it may answer with places in it."""
        snap = self._snap or (self.engine.look() if picture else Snapshot(""))
        ask = Ask(goal, snap, terminal=self.engine.terminal)
        if picture:
            ask.image, ask.image_scale, ask.origin = picture
        try:
            planned = [to_step(s, ask) for s in steps[:25]]
        except PlannerError as e:
            return f"Error: {e} Nothing was done."
        told = report(self.engine.act(planned, snap, said))
        try:
            return f"{told}\n\n{self.see(goal)}"
        except (ActionFailed, Declined) as e:
            return f"{told}\n{e}"


def report(result) -> str:
    did = "; ".join(s.describe() + (f" (its output: {s.label[:1500]})" if s.kind == "run" and s.label else "") for s in result.steps) or "nothing"
    return f"{'Done' if result.ok else 'Stopped'}: {did}." + (f" {result.message}" if result.message else "") + f" ({result.ms_total:.0f} ms)"


def encoded(data: bytes) -> str:
    return base64.b64encode(data).decode()

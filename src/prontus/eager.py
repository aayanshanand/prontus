"""Starts on the first part of a request while the rest is still being said.

"Open Gmail and summarise my last five mails": Gmail opens at "and". Only steps that are certain, need no model and can be
undone by doing nothing are taken early: opening an app or a site, scrolling and the volume. Everything else waits for the end.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from urllib.parse import urlsplit

from rapidfuzz import fuzz

from prontus.hindi import negated
from prontus.system import SERIOUS
from prontus.types import Step

_JOIN = re.compile(r",?\s+(?:and then|and|then|aur phir|aur|phir|uske baad)\s+|,\s+", re.I)
_LEAD = re.compile(r"^(?:(?:and then|and|then|aur phir|aur|phir|uske baad)\s+)+", re.I)
_QUIET = {"volume up", "volume down", "mute", "unmute", "brightness up", "brightness down", "play", "next", "previous"}


def harmless(steps: list[Step] | None) -> bool:
    """Nothing here can lose or send anything, or put words in a place."""
    def fine(s: Step) -> bool:
        return s.kind in {"open", "scroll", "wait"} or s.kind == "url" and not urlsplit(s.text).query or s.kind == "system" and s.text not in SERIOUS and s.text in _QUIET

    return bool(steps) and all(fine(s) for s in steps)


class Begun(str):
    """A request that was begun in a pause, though more words may come."""


def gentle(step: Step, role: str = "") -> bool:
    """Steps that only look or go somewhere. They can be done before the owner has finished, because nothing is lost if they turn out wrong."""
    return step.kind in {"open", "url", "scroll", "read", "wait", "point", "draw"} or step.kind == "click" and (role or step.role) in {"tab", "link"}


def rest_of(early: str, whole: str) -> str | None:
    """What came after the words that were begun with. None if it turned out to be something else."""
    begun, words = early.split(), whole.split()
    now = " ".join(words[:len(begun)])
    if len(words) < len(begun) or fuzz.ratio(re.sub(r"[^\w ]", "", early.lower()), re.sub(r"[^\w ]", "", now.lower())) < 85:
        return None
    return " ".join(words[len(begun):]).strip(" ,.")


def lead(text: str) -> str:
    """Without the "and" that is left when the first part has already been taken."""
    return _LEAD.sub("", text.strip())


class Eager:
    def __init__(self, sure: Callable[[str], list[Step] | None]):
        self._sure, self._taken, self._shut = sure, [], False

    def hear(self, partial: str) -> list[str]:
        """The parts that can be done now. A part is over once a word after "and" has been heard."""
        if self._shut:
            return []
        parts, out = _JOIN.split(partial.strip()), []
        for part in parts[len(self._taken):-1]:
            if not part.strip() or negated(part) or not harmless(self._sure(part.strip())):
                self._shut = True  # the order matters, so nothing after a part that has to wait
                break
            self._taken.append(part.strip())
            out.append(part.strip())
        return out

    def rest(self, final: str) -> str:
        """What is left to do of the whole request, once it is over."""
        taken, self._taken, self._shut = self._taken, [], False
        if not taken:
            return final
        pieces = [m.end() for m in _JOIN.finditer(final.strip())]
        heads = _JOIN.split(final.strip())
        if len(heads) <= len(taken) or any(fuzz.ratio(a.lower(), b.lower()) < 60 for a, b in zip(taken, heads, strict=False)):
            return "" if len(heads) <= len(taken) and fuzz.ratio(" ".join(taken).lower(), " ".join(heads).lower()) > 60 else final
        return final.strip()[pieces[len(taken) - 1]:]

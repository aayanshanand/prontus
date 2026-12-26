"""What is where: turns a list of controls into a picture in words.

A person sees a bar at the top, a list on the left and the thing itself in the middle, and knows which "Add to cart" belongs to which
shoe. A plain list has none of that. This puts it back from the places of the controls alone, in about a millisecond and without a model:
the parts of the window in reading order, a line on how it is laid out, and for controls with the same name what each belongs to.
"""

from __future__ import annotations

import re
from collections import Counter

from prontus.types import Element, Rect, Snapshot

PARTS = ("Along the top", "On the left", "In the middle", "On the right", "Along the bottom")
_SPOT = {"top": "top", "upper": "top", "upar": "top", "bottom": "bottom", "lower": "bottom", "neeche": "bottom", "niche": "bottom",
         "left": "left", "baayein": "left", "right": "right", "daayein": "right", "middle": "middle", "centre": "middle", "center": "middle", "beech": "middle"}
_WORDS = "|".join(_SPOT)
_AT = re.compile(rf"(.+?)\s+(?:on|at|in|to|from)\s+(?:the\s+)?((?:{_WORDS})(?:[\s-]+(?:{_WORDS}))?)(?:\s+(?:hand\s+)?(?:side|corner|of\b.*))?", re.I)
_FRONT = re.compile(rf"(?:the\s+)?((?:{_WORDS})(?:[\s-]+(?:{_WORDS}))?)\s*(?:most\s+|wal[aei]\s+|side\s+wal[aei]\s+|side\s+)?(.+)", re.I)


def frame(snap: Snapshot) -> Rect | None:
    if snap.window is not None and snap.window.w > 200 and snap.window.h > 150:
        return snap.window
    return None


def part(e: Element, window: Rect) -> int:
    """Which of PARTS this control is in. A wide one belongs to the middle, however far left it begins."""
    if e.rect is None:
        return 2
    x, y = (e.rect.center[0] - window.x) / window.w, (e.rect.center[1] - window.y) / window.h
    if y < min(0.13, 110 / window.h):
        return 0
    if y > 1 - min(0.07, 60 / window.h):
        return 4
    if e.rect.w < 0.32 * window.w:
        if x < 0.21:
            return 1
        if x > 0.80:
            return 3
    return 2


def spot(rect: Rect, window: Rect) -> str:
    """ "top right", in words."""
    x, y = (rect.center[0] - window.x) / window.w, (rect.center[1] - window.y) / window.h
    down = "top" if y < 0.33 else "bottom" if y > 0.67 else ""
    across = "left" if x < 0.33 else "right" if x > 0.67 else ""
    return f"{down} {across}".strip() or "middle"


def ordered(elements: list[Element], window: Rect | None) -> list[tuple[str, list[Element]]]:
    """The parts that have something in them, each in reading order. One nameless part if nothing is known about the places."""
    if window is None or sum(e.rect is not None for e in elements) < 0.8 * len(elements):
        return [("", elements)]
    parts: dict[int, list[Element]] = {}
    for e in elements:
        parts.setdefault(part(e, window), []).append(e)
    if len(parts) < 2:
        return [("", elements)]
    return [(PARTS[n], parts[n]) for n in sorted(parts)]  # the app's own order inside, which is how it is meant to be read


def owners(snap: Snapshot, shown: list[Element]) -> dict[int, str]:
    """For controls that share a name: the words each one belongs to, by the nearest text that is not shared itself."""
    counted = Counter((e.role, e.label) for e in shown if e.label)
    twins = [e for e in shown if e.rect is not None and counted[e.role, e.label] > 1 and e.role in {"button", "link", "checkbox", "menuitem", "popup", "field", "image"}]
    if not twins or len(twins) > 60:
        return {}
    names = Counter(e.label for e in snap.elements if e.label)
    signs = [e for e in snap.elements if e.rect is not None and names[e.label] == 1 and 3 < len(e.label) < 140 and e.role in {"text", "heading", "link", "image", "row"}]
    out: dict[int, str] = {}
    for e in twins:
        x, y = e.rect.center
        best, far = None, 420.0
        for s in signs:
            if s is e or s.label == e.label:
                continue
            r = s.rect
            dx = max(r.x - x, 0.0, x - r.x - r.w)
            dy = max(r.y - y, 0.0, y - r.y - r.h)
            # What a button belongs to is beside it on the same line, or above it. Below it is mostly the next thing.
            away = dx * 1.3 + dy * (2.2 if r.y > y else 1.0) - (30 if s.role in {"heading", "link"} else 0)
            if away < far:
                best, far = s, away
        if best is not None:
            out[e.id] = best.label[:60]
    return out if len(set(out.values())) > 1 else {}


def layout(snap: Snapshot) -> str:
    """One line on how the window is laid out."""
    window = frame(snap)
    named = [e for e in snap.elements if e.label]
    if window is None or len(named) < 6:
        return ""
    out = []
    for name, inside in ordered(named, window):
        if not name:
            return ""
        kinds = Counter(e.role for e in inside).most_common(3)
        heads = [e.label[:40] for e in inside if e.role == "heading"][:2]
        out.append(f"{name.lower()} {', '.join(f'{n} {k}' + ('s' if n > 1 else '') for k, n in kinds)}" + (f" under “{' / '.join(heads)}”" if heads else ""))
    return "; ".join(out)


def aim(words: str) -> tuple[str, set[str]] | None:
    """ "save button on the top right" -> ("save", {"top", "right"}). None if no place was named."""
    words = words.strip(" .!?")
    if m := _AT.fullmatch(words):
        name, where = m[1], m[2]
    elif m := _FRONT.fullmatch(words):
        name, where = m[2], m[1]
    else:
        return None
    name = re.sub(r"^(?:the|that|this)\s+|\s+(?:button|icon|link|tab|one|wal[aei])$", "", name.strip(), flags=re.I).strip()
    places = {_SPOT[w.lower()] for w in re.split(r"[\s-]+", where) if w.lower() in _SPOT}
    return (name, places) if name and places else None


def pick(among: list[Element], places: set[str], window: Rect) -> Element | None:
    """The one of these that is furthest that way, if that is clear."""
    def score(e: Element) -> float:
        x, y = (e.rect.center[0] - window.x) / window.w, (e.rect.center[1] - window.y) / window.h
        marks = {"left": 1 - x, "right": x, "top": 1 - y, "bottom": y, "middle": 1 - abs(x - 0.5) - abs(y - 0.5)}
        return sum(marks[p] for p in places) / len(places)

    ranked = sorted((e for e in among if e.rect is not None), key=score, reverse=True)
    if not ranked or score(ranked[0]) < 0.5 or len(ranked) > 1 and score(ranked[0]) - score(ranked[1]) < 0.03:
        return None
    return ranked[0]

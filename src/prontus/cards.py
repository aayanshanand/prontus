# ruff: noqa: E501 (one kind of card per line)
"""Cards: answers worth more than a line of text, laid out. A table, a list, a checklist, a draft, a few figures, a timer that
counts, the plan of a long task with its ticks, or a question with its choices.

A model may fill one in, so everything here is checked and cut to size, and what the buttons do is decided by us, never by the model.
"""

from __future__ import annotations

import re
import time
from datetime import datetime
from urllib.parse import urlsplit

KINDS = {"table", "list", "checklist", "facts", "draft"}  # those a model may make
BUTTONS = {
    "table": ("copy", "notes"), "facts": ("copy", "notes"), "list": ("copy", "notes", "reminders"), "checklist": ("copy", "notes", "reminders"),
    "draft": ("copy", "type", "notes"), "reminder": ("open_reminders", "undo"), "event": ("open_calendar",), "timer": (), "plan": ("stop",),
    "question": (), "agenda": ("copy", "open_calendar"),
}
_BULLET = re.compile(r"^\s*(?:[•*\-–]|\d{1,2}[.)])\s+(.+)$")
_ROW = re.compile(r"^\s*\|(.+)\|\s*$")


def _words(value: object, most: int) -> str:
    return " ".join(str(value).split())[:most] if isinstance(value, str | int | float) and not isinstance(value, bool) else ""


def _link(value: object) -> str:
    return value[:500] if isinstance(value, str) and re.fullmatch(r"https://[^\s\"'<>]+", value) else ""


def clean(raw: object) -> dict | None:
    """A card a model wrote, or None if there is nothing in it to show."""
    if not isinstance(raw, dict) or raw.get("kind") not in KINDS:
        return None
    kind, card = raw["kind"], {"kind": raw["kind"], "title": _words(raw.get("title"), 90), "sub": _words(raw.get("sub"), 120)}
    if kind == "table":
        rows = [[_words(c, 90) for c in r[:6]] for r in raw.get("rows") or [] if isinstance(r, list) and r][:14]
        head = [_words(c, 40) for c in raw["head"][:6]] if isinstance(raw.get("head"), list) else []
        wide = max((len(r) for r in [head, *rows]), default=0)
        if not rows or wide < 2:
            return None
        card |= {"head": head + [""] * (wide - len(head)) if head else [], "rows": [r + [""] * (wide - len(r)) for r in rows]}
    elif kind == "draft":
        text = str(raw.get("text") or "").strip()[:4000]
        if not text:
            return None
        card["text"] = text
    else:
        items = []
        for x in raw.get("items") or []:
            x = x if isinstance(x, dict) else {"text": x}
            if text := _words(x.get("text"), 220):
                url = _link(x.get("url"))
                host = (urlsplit(url).hostname or "").removeprefix("www.")
                more = " · ".join(p for p in (_words(x.get("more"), 260), host) if p)  # so that it shows where a link goes
                items.append({"text": text, "more": more, "url": url, "when": _words(x.get("when"), 16)})
        if not items:
            return None
        card["items"] = items[:20]
    return card


def from_text(text: str) -> dict | None:
    """An answer that is already a table or a list, only written out in signs."""
    lines = [line for line in text.strip().splitlines() if line.strip()]
    rows = [[c.strip().strip("*") for c in m[1].split("|")] for line in lines if (m := _ROW.match(line))]
    if len(rows) >= 3 and all(re.fullmatch(r":?-{2,}:?", c) for c in rows[1]):
        return clean({"kind": "table", "title": _title(lines[0]) if not _ROW.match(lines[0]) else "", "head": rows[0], "rows": rows[2:]})
    points = [m[1].replace("**", "") for line in lines if (m := _BULLET.match(line))]
    if len(points) >= 3 and len(points) >= len(lines) - 2:
        return clean({"kind": "list", "title": _title(lines[0]) if not _BULLET.match(lines[0]) else "", "items": points})
    return None


def _title(line: str) -> str:
    return line.strip(" #*:").strip()


def plain(card: dict) -> str:
    """The same as text, for copying, for Notes and for reading aloud."""
    out = [card.get("title", "")]
    if card.get("rows"):
        out += ["\t".join(r) for r in ([card["head"]] if card.get("head") else []) + card["rows"]]
    for x in card.get("items", []):
        out.append(("- " if card["kind"] != "facts" else "") + ": ".join(p for p in ((x["text"], x.get("more", "")) if card["kind"] != "facts" else (x.get("more", ""), x["text"])) if p)
                   + (f" {x['url']}" if x.get("url") else ""))
    if card.get("text"):
        return card["text"]
    return "\n".join(line for line in out if line)


# ---- cards we make ourselves, without a model

def reminder(what: str, moment: datetime | None, spoken: str = "") -> dict:
    return {"kind": "reminder", "title": what[:1].upper() + what[1:], "sub": spoken[:1].upper() + spoken[1:] if moment else "No time set"}


def event(what: str, spoken: str, minutes: int = 60) -> dict:
    return {"kind": "event", "title": what, "sub": f"{spoken[:1].upper() + spoken[1:]}, {minutes} minutes"}


def timer(seconds: int, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    return {"kind": "timer", "title": "Timer", "from": now, "end": now + seconds, "sub": "Rings at " + time.strftime("%I:%M %p", time.localtime(now + seconds)).lstrip("0")}


def agenda(events: list[tuple[datetime, datetime, str, bool]], days: int, now: datetime | None = None) -> dict | None:
    if not events:
        return None
    now = now or datetime.now()
    items = [{"lead": "All day" if whole else start.strftime("%I:%M %p").lstrip("0"), "text": title[:120], "more": "Now" if not whole and start <= now < end else "",
              "url": "", "when": "", "past": not whole and end <= now} for start, end, title, whole in events[:14]]
    return {"kind": "agenda", "title": "Today" if days == 0 else "Tomorrow", "sub": f"{len(events)} in your calendar", "items": items}


def plan(parts: list[str], at: int) -> dict:
    return {"kind": "plan", "title": "Working on it" if at < len(parts) else "Finished", "sub": f"{min(at, len(parts))} of {len(parts)} done", "at": at,
            "items": [{"text": p, "more": "", "url": "", "when": ""} for p in parts]}


def question(text: str, choices: list[str]) -> dict:
    return {"kind": "question", "title": text[:400], "sub": "Say it, type it, or pick one" if choices else "Say it or type it. I will wait", "choices": choices[:5]}


def with_buttons(card: dict) -> dict:
    return {**card, "buttons": list(BUTTONS.get(card["kind"], ()))}

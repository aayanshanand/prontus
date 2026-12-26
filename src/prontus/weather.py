# ruff: noqa: E501 (one way of asking per line)
"""The weather, straight from wttr.in, without a browser or a model. Only the name of the place is sent, or none for here."""

from __future__ import annotations

import json
import re
from urllib.parse import quote

_DAY = r"(?P<day>today|tomorrow|now|right now|currently|tonight)"
_ASKS = [re.compile(p, re.I) for p in (
    rf"(?:please )?(?:(?:what|how)(?:'?s| is| will be)? |tell me |check |show(?: me)? )?(?:the )?(?:current )?(?:weather|temperature)(?: like| be| going to be)*(?: {_DAY})?(?: (?:in|at|for|of) (?P<place>[a-z][a-z .'-]+?))?(?: (?P<day2>today|tomorrow|now|right now|tonight))?",
    r"(?P<place>[a-z][a-z .'-]+?) weather(?: (?P<day>today|tomorrow|now))?",
    r"(?:will|is) it (?:going to )?(?:rain|raining)(?: (?P<day>today|tomorrow|now|tonight))?(?: in (?P<place>[a-z][a-z .'-]+?))?(?: (?P<day2>today|tomorrow))?",
    r"(?:(?P<day>aaj|kal|abhi) )?(?:(?P<place>(?!(?:aaj|kal|abhi|ka|ki|mein|me|mausam|weather|temperature)\b)[a-z][a-z .'-]*?) )?(?:ka |mein |me |ki )?(?:(?P<day2>aaj|kal|abhi) )?(?:ka |ki )?(?:mausam|weather|temperature)(?: kaisa| kya| kitna)?(?: hai| rahega| hoga| batao| bata do| dikhao)*",
)]
_NOT = {"the", "ka", "ki", "what is", "whats", "how is", "hows", "show", "tell", "check", "open", "like", "me", "my"}

_NO_PLACE = re.compile(r"^(?:write|close|type|play|turn|open|mail|email|send|search|find|a|about|my|this|set|draw|read|delete|remind)\b|\b(?:about|cpu|battery|gpu|body|oven|room|mac|laptop|off|on|stormy)\b", re.I)


def asked(request: str) -> tuple[str, int] | None:
    """The place ("" for here) and the day, 0 or 1. None if this is about something else."""
    text = re.sub(r"[?.!]+$", "", request.strip())
    for pattern in _ASKS:
        if m := pattern.fullmatch(text):
            g = m.groupdict()
            place = (g.get("place") or "").strip()
            day = (g.get("day") or g.get("day2") or "").lower()
            if place.lower() in _NOT or _NO_PLACE.search(place) or len(place.split()) > 4 or re.search(r"\b(?:open|app|and|then|widget|search|google)\b", place, re.I):
                return None
            return place, int(day in {"tomorrow", "kal"})
    return None


def address(place: str) -> str:
    return f"https://wttr.in/{quote(place)}?format=j1"


def read(raw: str) -> dict:
    data = json.loads(raw)
    now, days, near = data["current_condition"][0], data["weather"], (data.get("nearest_area") or [{}])[0]
    town = ((near.get("areaName") or [{}])[0].get("value") or "").strip()

    def day(d: dict) -> dict:
        hours = d["hourly"]
        return {"high": d["maxtempC"], "low": d["mintempC"], "rain": max(int(h["chanceofrain"]) for h in hours), "sky": hours[len(hours) // 2]["weatherDesc"][0]["value"].strip()}

    return {"town": town, "now": now["temp_C"], "feels": now["FeelsLikeC"], "damp": now["humidity"], "wind": now["windspeedKmph"],
            "sky": now["weatherDesc"][0]["value"].strip(), "days": [day(d) for d in days[:2]]}


def say(w: dict, place: str, day: int, hindi: bool) -> tuple[str, dict]:
    """One sentence, and the card for it."""
    town, d = place.title() or w["town"] or ("Yahan" if hindi else "Here"), w["days"][min(day, len(w["days"]) - 1)]
    if day:
        text = (f"{town} mein kal {d['low']} se {d['high']}°C rahega, baarish ka chance {d['rain']}%." if hindi else
                f"Tomorrow in {town}: {d['low']} to {d['high']}°C, {d['sky'].lower()}, {d['rain']}% chance of rain.")
        items = [(f"{d['high']}°C", "high"), (f"{d['low']}°C", "low"), (f"{d['rain']}%", "rain")]
    else:
        text = (f"{town} mein abhi {w['now']}°C hai. Aaj {d['low']} se {d['high']}°C, baarish ka chance {d['rain']}%." if hindi else
                f"It is {w['now']}°C in {town}, {w['sky'].lower()}. Today {d['low']} to {d['high']}°C, {d['rain']}% chance of rain.")
        items = [(f"{w['now']}°C", "now"), (f"{d['low']} to {d['high']}°C", "today"), (f"{d['rain']}%", "rain"), (f"{w['damp']}%", "humidity")]
    return text, {"kind": "facts", "title": f"{town}, tomorrow" if day else town, "sub": f"{d['sky'] if day else w['sky']} · wttr.in",
                  "items": [{"text": a, "more": b, "url": "", "when": ""} for a, b in items]}


def words(raw: str) -> str:
    """For a model that asked."""
    return " ".join(say(read(raw), "", day, False)[0] for day in (0, 1))

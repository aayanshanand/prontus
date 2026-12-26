"""One short line about what was just done, for steps that say nothing themselves. In the language of the request."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from prontus.hindi import is_hindi
from prontus.reflex import SEARCH, SITES
from prontus.types import Result, Step

_CONTROLS = {
    "volume up": ("Volume up.", "Volume badha diya."), "volume down": ("Volume down.", "Volume kam kar diya."),
    "mute": ("Muted.", "Mute kar diya."), "unmute": ("Sound is back on.", "Awaaz chalu kar di."),
    "brightness up": ("Brighter.", "Brightness badha di."), "brightness down": ("Dimmer.", "Brightness kam kar di."),
    "dark on": ("Dark mode is on.", "Dark mode laga diya."), "dark off": ("Light mode is on.", "Light mode laga diya."),
    "record on": ("Recording the whole screen. Say “stop recording” to end.", "Poori screen record ho rahi hai. “Stop recording” bolo to band hogi."),
    "record off": ("The recording is on your desktop.", "Recording desktop pe hai."),
    "next": ("Next one.", "Agla laga diya."), "previous": ("Previous one.", "Pichla laga diya."),
}


def searched(address: str) -> str:
    """What a search address looks for."""
    query = parse_qs(urlsplit(address).query)
    return next((query[k][0] for k in ("q", "search_query", "k", "keywords", "search") if query.get(k)), "")


def told(request: str, result: Result) -> str:
    """Empty when the result speaks for itself, such as scrolling."""
    if not result.ok or not result.steps:
        return ""
    steps = [s for s in result.steps if s.kind not in {"wait", "scroll"}]
    if not steps:
        return ""
    return _line(steps[-1], steps)[is_hindi(request)]


def _line(step: Step, steps: list[Step]) -> tuple[str, str]:
    match step.kind:
        case "open":
            return f"{step.text} is open.", f"{step.text} khol diya."
        case "url":
            url = urlsplit(step.text)
            host = (url.hostname or step.text).removeprefix("www.")
            known = [n for n, address in {**SITES, **SEARCH}.items() if urlsplit(address).hostname.removeprefix("www.") == host]
            site = known[0] if known else host
            site = {"youtube": "YouTube", "github": "GitHub", "linkedin": "LinkedIn"}.get(site, site.title() if known else site)
            asked = searched(step.text)
            if asked:
                return f"Searched {site} for “{asked[:60]}”.", f"{site} pe “{asked[:60]}” dhundh diya."
            return f"{site} is open.", f"{site} khol diya."
        case "type":
            return "Typed it.", "Likh diya."
        case "click" | "double_click":
            name = step.label[:50]
            return (f"Clicked “{name}”.", f"“{name}” click kar diya.") if name else ("Clicked it.", "Click kar diya.")
        case "point" | "draw":
            return f"“{step.label[:50]}” is here.", f"“{step.label[:50]}” yahan hai."
        case "sketch":
            name = step.label or "it"
            return f"Drew {name}.", f"{name.capitalize()} bana diya."
        case "press":
            if step.keys in {"cmd+shift+5", "shift+cmd+5"}:
                return "The recording bar is open. Pick the screen or a window, then click Record.", "Recording bar khul gaya. Screen ya window chuno, phir Record dabao."
            if any(s.kind == "type" for s in steps):
                return "Typed it.", "Likh diya."
            return "Done.", "Ho gaya."
        case "system":
            if step.text in _CONTROLS:
                return _CONTROLS[step.text]
            if step.text.startswith("volume "):
                return f"Volume is at {step.text[7:]}.", f"Volume {step.text[7:]} kar diya."
    return "Done.", "Ho gaya."

# ruff: noqa: E501 (word lists read best as plain lines)
"""What to do with a stretch of speech before it becomes a request: wait for the rest, take it as dictation, or let it go.

A phrase that stops in the middle ("so what I want is") costs a few seconds if it is sent to a model, and the answer is only
"your message was cut off". It is held instead, and joined to what comes next.
"""

from __future__ import annotations

import re
import time

from prontus.hindi import WORDS
from prontus.hinglish import HINDI, _real

_HINDI, _HINDI_KEYS = frozenset({*HINDI.values(), *WORDS.values()}), frozenset({*HINDI, *WORDS})
HOLD = 5.0  # seconds an unfinished phrase waits for its other half

_OPEN_END = re.compile(r"\b(?:to|the|a|an|and|or|like|if|we|i|that|is|are|was|of|for|with|my|your|because|so|but|then|when|which|also|want|"
                       r"should|can|will|ki|ko|ke|ka|mein|se|aur|ya|agar|matlab|jo|toh|lekin|mera|meri)[\s,.…]*$", re.I)
_BEGINS = re.compile(r"\b(?:open|search|find|go to|look (?:up|for|at)|write|type|draft|send|reply|create|make|set|add|book|order|compare|check|summari[sz]e|explain|tell me|show me|help me|"
                     r"remind|play|download|prepare|plan|research|list|collect|fill|please|can you|could you|i want|i need|i would like|let'?s|first|mujhe|mere liye|kholo|khol|"
                     r"dhundo|likho|batao|bhejo|karo|kar do|dikhao|banao|chahiye)\b", re.I)
_WHOLE = re.compile(r"^(?:turn|switch|log|sign|zoom|scroll|go|take|what|who|where|how)\b.{0,24}$", re.I)
_START = re.compile(r"(?:please |can you |now )?(?:(?:start|starty|begin|started) (?:typing|dictation|dictating|writing)|dictate|dictation(?: mode)?(?: on)?|"
                    r"(?:type|write)(?: down)?(?: (?:what|whatever|everything|to what|exactly what) i(?: am|'m)? (?:say|saying|speak|speaking|tell)(?: you)?)?|"
                    r"(?:jo|main|jo main|jo bhi)(?: main)? (?:bolu|bolun|bol raha hoon|kahu|bolta hoon) (?:wo |woh )?(?:likho|likhte jao|type karo)|likhna shuru karo)[\s.!]*", re.I)
_STOP = re.compile(r"(?:ok(?:ay)? |please )?(?:(?:stop|end|finish|done|quit)(?: the)?(?: typing| dictation| dictating| writing)?|that'?s (?:it|all)|(?:type|typing|likhna) band karo|bas(?: karo)?)[\s.!]*", re.I)
_LINE = re.compile(r"(?:new|next) (?:line|paragraph)|nay?i line", re.I)
_UNDO = re.compile(r"(?:scratch|delete|undo|remove) (?:that|this|it|last)|(?:ye|yeh|isko) hatao", re.I)
_SEND = re.compile(r"(?:ok(?:ay)? )?(?:send(?: it| this| that)?(?: (?:message|prompt|now))?|submit(?: it)?|(?:isko |ise )?bhej ?do)[\s.!]*", re.I)


def unfinished(text: str) -> bool:
    """Whether more is surely coming."""
    text = text.strip()
    return bool(text) and not text.endswith("?") and bool(_OPEN_END.search(text)) and not _WHOLE.match(text)


def asks_for(text: str) -> bool:
    """Whether a long stretch of speech began as a request, and so is not the song in the background."""
    return bool(_BEGINS.search(" ".join(text.split()[:9])))


def sense(text: str) -> bool:
    """Enough words that are English or Hindi. A television in another language has one by chance at most."""
    words = re.findall(r"[a-z']{2,}|[\u0900-\u097f]+", text.lower())
    if any(re.fullmatch(r"khol\w*|chala\w*|bata\w*|dikha\w*|likh\w*|karo|band|open|close|play|search|click", w) for w in words):
        return True
    return sum(_real(w) or w in _HINDI or w in _HINDI_KEYS for w in words) >= 0.4 * len(words) if words else False


class Desk:
    """Holds the state between two stretches of speech. `hear` returns what to do as (kind, words):
    "run" a request, "type" the words, "press" keys, "hold" and wait, "drop", "dictate" for the start and "end" for the end of it."""

    def __init__(self) -> None:
        self.typing, self._held, self._at = False, "", -1e9

    def hear(self, text: str, certain: bool, now: float | None = None) -> tuple[str, str]:
        now = time.monotonic() if now is None else now
        text = text.strip()
        if self.typing:
            return self._dictation(text)
        joined = bool(self._held) and now - self._at < HOLD
        if self._held and now - self._at < HOLD:
            text, certain = f"{self._held.rstrip(' .…,')} {text[:1].lower() + text[1:]}", False
        self._held = ""
        if _START.fullmatch(text):
            self.typing = True
            return "dictate", ""
        if not certain and not joined and len(text.split()) == 1:
            return "drop", text  # "ka" and "gre" are scraps of a song or of a longer sentence
        if not certain and not joined and len(text.split()) <= 6 and not sense(text) and not unfinished(text):
            return "drop", text
        if not certain and unfinished(text):
            self._held, self._at = text, now
            return "hold", text
        return "run", text

    def _dictation(self, text: str) -> tuple[str, str]:
        if _STOP.fullmatch(text):
            self.typing = False
            return "end", ""
        if _SEND.fullmatch(text):
            self.typing = False
            return "run", "send this message"
        if _LINE.fullmatch(text.strip(" .")):
            return "press", "shift+return"
        if _UNDO.fullmatch(text.strip(" .")):
            return "press", "cmd+z"
        return "type", text + " "

    def late(self, now: float | None = None) -> str:
        """An unfinished phrase nobody finished. Worth trying only if it says something."""
        now = time.monotonic() if now is None else now
        if not self._held or now - self._at < HOLD - 0.5:
            return ""
        held, self._held = self._held, ""
        return held if len(held.split()) > 4 else ""


# ---- names as they are often heard

_GO = r"(open|go to|goto|switch to|launch|visit|start|show|show me|khol|kholo)"
_HEARD = {"claude": r"cloud|clod|claud|clawed|clawd|klaud|cloud app|claude app|cloud ai", "gmail": r"g ?mary|gee mail|g mail|jimail|ji mail|e ?mail app", "youtube": r"you|u tube|you tube|utube",
          "whatsapp": r"what'?s app|watts app|whats up|what'?s up", "linkedin": r"linked in|link din", "chatgpt": r"chat gpt|chat g p t|chat jpt|chad gpt", "vs code": r"bies ko|v s code|vs ?ko|we as code|bs code",
          "github": r"git hub|get hub", "chrome": r"crome|krom|chrom|groom"}


def right_names(text: str, installed: set[str] = frozenset()) -> str:
    """ "Go to cloud app" means Claude, unless there really is an app called Cloud. "Fast dot com" is fast.com."""
    text = re.sub(r"\b([\w-]+)\s+dot\s+(com|in|org|net|io|ai|co|dev|app)\b", r"\1.\2", text, flags=re.I)
    if re.fullmatch(r"(?:search|visit)?\s*[\w-]+\.(?:com|in|org|net|io|ai|co|dev|app)[\s.]*", text.strip(), re.I):
        return "open " + re.sub(r"^(?:search|visit)\s+", "", text.strip(" ."), flags=re.I)
    for name, heard in _HEARD.items():
        m = re.fullmatch(rf"((?:please |now |ok )?{_GO}(?: the)?) (?:{heard})( app| tab| website)?[\s.!]*", text.strip(), re.I)
        if m and not any(a.lower() == m[0].split()[-1].lower() for a in installed):
            return f"{m[1]} {name}{' tab' if (m[3] or '').strip().lower() == 'tab' else ''}"
    return text

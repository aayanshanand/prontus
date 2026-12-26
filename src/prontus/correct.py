"""Fixes what was misspelt or misheard in a command: "opun notez", "sreenshot", "scrol donw", "crome".

Only words that belong to commands are touched: verbs, app names, sites, folders. Text to type, search or send is never changed.
A correction is used only when the request made no sense as it was, and does make sense afterwards.
"""

from __future__ import annotations

import re
from importlib.resources import files

from rapidfuzz import fuzz, process
from rapidfuzz.distance import DamerauLevenshtein

from prontus.hindi import _MAKE
from prontus.reflex import SEARCH, SITES

VERBS = ["open", "close", "launch", "start", "quit", "scroll", "down", "up", "left", "right", "click", "press", "type", "write", "search", "youtube", "google", "play", "pause", "stop", "music", "song", "next", "previous", "volume", "brightness", "mute", "unmute", "screenshot", "lock", "screen", "dark", "light", "mode", "save", "copy", "paste", "undo", "redo", "select", "all", "window", "tab", "new", "back", "forward", "refresh", "reload", "zoom", "in", "out", "print", "downloads", "desktop", "documents", "settings", "bluetooth", "wifi", "timer", "alarm", "minutes", "weather", "remind", "message", "folder", "mac", "turn", "on", "off", "the", "my", "a", "to", "for", "and", "then", "please", "on", "of", "at", "take", "set", "show", "go", "into", "full", "trash", "kholo", "khol", "karo", "kar", "do", "band", "likho", "dhundo", "chalao", "bajao", "dikhao", "badhao", "kam", "zyada", "neeche", "upar", "awaaz", "gaana", "lagao", "agla", "pichla", "pe", "mein", "aur", "ko", "mujhe"]
# Common English words that look like a slip of one of ours, such as "share" and "save". They mean what they say.
REAL = set(files("prontus").joinpath("real_words.txt").read_text(encoding="utf-8").split())
SLIPS = {"teh": "the", "hte": "the", "adn": "and", "nad": "and", "fo": "for", "ot": "to"}
# What follows these is the owner's own text.
_OWN = re.compile(r"\b(?:type|write|dictate|saying|that|for|message|note|remind me to|called|named|likho|likh|ki|play|search|google)\b", re.I)


class Corrector:
    def __init__(self, apps: list[str]):
        names = [*apps, *SITES, *SEARCH]
        self._names = {w.lower() for n in names for w in re.findall(r"[^\W\d_]{3,}", n)}
        self._words = sorted({*VERBS, *self._names})
        self._known = set(self._words)

    def fix(self, request: str) -> str | None:
        """The request with its command words put right, or None if there was nothing to fix."""
        words, out, changed, own = request.split(), [], False, False
        if len(words) > 8 or _MAKE.search(request):
            return None  # long requests hold the owner's own words, and "shayari" is not a slip of Safari
        for i, word in enumerate(words):
            bare = word.strip(".,!?").lower()
            if not own and bare in SLIPS:
                out.append(SLIPS[bare])
                changed = True
                continue
            if own or len(bare) < 3 or bare in self._known or bare in REAL or not bare.isalpha() or not bare.isascii():
                out.append(word)
            elif best := self._nearest(bare):
                out.append(best)
                bare, changed = best, True
            else:
                out.append(word)
            own = own or bool(i or len(words) > 2) and bool(_OWN.fullmatch(bare))
        return " ".join(out) if changed else None

    def _nearest(self, word: str) -> str | None:
        limit = 1 if len(word) <= 4 else 2 if len(word) <= 8 else 3
        hits = []
        for other, score, _ in process.extract(word, self._words, scorer=fuzz.ratio, limit=6, score_cutoff=62):
            distance = DamerauLevenshtein.distance(word, other)
            if distance <= limit and len(other) > 2:
                # Slips rarely touch the first letter, so prefer words that share it.
                hits.append((distance + (0 if other[0] == word[0] else 1), -score, other))
        hits.sort()
        if not hits or (len(hits) > 1 and hits[0][0] == hits[1][0] and abs(hits[0][1] - hits[1][1]) < 1):
            return None  # two words fit equally well, so guessing could be wrong
        return hits[0][2] if hits[0][0] <= limit else None

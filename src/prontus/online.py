# ruff: noqa: E501
"""A third ear, for the phrases that the two on this Mac cannot make out. Off until the owner has said yes to it.

It gets the sound of that one phrase, the names on the screen, what was said before, and what the other two heard, so it understands the way a
person would who has been listening all along. What it corrects is learned (accent.py), so it is needed less and less."""

from __future__ import annotations

import base64
import io
import json
import re
import time
import urllib.error
import urllib.request
import wave
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

from rapidfuzz import fuzz

from prontus import hinglish
from prontus.careful import _listed, _name

URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
NOTICE = ("Some of what you say I cannot make out by myself. May Google's Gemini listen to just those phrases? It gets the sound of the phrase and a few names from your screen, "
          "and on its free plan Google may use them to improve its products. Everything else stays on this Mac.")
WAIT = 1.7  # seconds a request waits for it at most
_TASK = """Write down what this person says to {name}, the assistant on their Mac. They are Indian and mix English, Hindi and Hinglish in one sentence.
Write Hindi words in English letters, the way people type them ("volume thoda kam karo"). Never translate, never answer, never add anything.
It is nearly always a command: open, play, search, click, type, draw, scroll, send, or a question. Prefer the reading that makes sense as one.
In front of them: {front}
Names that may come up: {names}
They said before: {before}
Two weak recognisers heard: "{first}" and "{second}"
Answer with the words only. If nobody speaks to an assistant here, answer with a single dash."""


def doubtful(first: str, second: str, chosen: str, sure: Callable[[str], bool]) -> bool:
    """Worth another ear: the two disagree, or what they agree on holds words that nobody uses."""
    if not chosen or sure(chosen):
        return False
    if not first or not second or hinglish.odd(second) or _listed(second, ()):
        return True
    squash = [re.sub(r"\W+", "", hinglish.write(t, ()).lower()) for t in (first, second)]
    if fuzz.ratio(*squash) < 78:
        return True
    words = re.findall(r"[A-Za-z]{3,}", chosen)
    return len(words) > 1 and sum(_name(w) for w in words) >= max(1, len(words) // 3)


def sound(audio) -> bytes:
    import numpy as np

    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


class Online:
    def __init__(self, key: Callable[[], str | None], model: str, name: str = "Prontus", around: Callable[[], dict] = dict, url: str = URL):
        self._key_of, self._key, self._model, self._name, self._around, self._url = key, None, model, name, around, url
        self._pool, self._rest = ThreadPoolExecutor(2, thread_name_prefix="online ear"), 0.0

    @property
    def awake(self) -> bool:
        return time.monotonic() >= self._rest

    def start(self, audio, first: str, second: str) -> Future:
        return self._pool.submit(self.read, audio, first, second)

    def read(self, audio, first: str, second: str) -> str:
        """The words, or nothing if it has nothing better."""
        if not self.awake:
            return ""
        self._key = self._key or self._key_of()
        if not self._key:
            self._rest = time.monotonic() + 600
            return ""
        now = self._around()
        words = _TASK.format(name=self._name, front=now.get("front") or "nothing", names=", ".join(now.get("names") or []) or "none", before=now.get("before") or "nothing", first=first[:300], second=second[:300])
        body = {"contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(sound(audio)).decode()}}, {"text": words}]}],
                "generationConfig": {"temperature": 0, "maxOutputTokens": 300}}
        ask = urllib.request.Request(self._url.format(self._model), json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": self._key})  # noqa: S310  a fixed https address
        try:
            with urllib.request.urlopen(ask, timeout=6) as res:  # noqa: S310
                parts = json.load(res)["candidates"][0]["content"]["parts"]
        except urllib.error.HTTPError as e:
            self._rest = time.monotonic() + (900 if e.code == 429 else 3600 if e.code in {400, 401, 403} else 60)
            return ""
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            return ""
        text = " ".join("".join(p.get("text") or "" for p in parts if not p.get("thought")).split()).strip("\"“”' ")
        if text in {"-", "–", "—", ""} or hinglish.odd(text) and not re.search(r"[\u0900-\u097f]", text) or len(text) > 60 + 3 * max(len(first), len(second)):
            return ""
        return hinglish.write(text, ()).rstrip(".।")

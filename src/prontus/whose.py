"""Whose voice is it? Once the owner has read eight sentences aloud, everybody else, the television and the songs are ignored.

What is kept is one row of numbers per sentence in voice.json, readable by the owner only. No sound is kept, nothing leaves this Mac,
and "forget my voice" deletes it. The model is CAM++ (28 MB, Apache 2.0). With recordings of seven people it missed the right one in none of
about 20 phrases of three seconds, and let in a wrong one about once in a hundred. Short phrases are harder, so they get more leeway, and so does a whisper.
Saying our name first always gets through, for the day the owner has a cold; but a yes to a question has to be in the owner's voice.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.request
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from prontus.private import writer

MODEL = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/{MODEL}"
SIZE = 28281165
RATE, LONGEST = 16000, 8 * 16000
SENTENCES = ("Open Chrome and search for cheap flights to Goa", "Kal subah nau baje mujhe yaad dilana", "Scroll down and click on the second one",
             "YouTube pe Arijit ka gaana chalao aur volume thoda kam karo", "Downloads folder kholo aur nayi wali file dikhao", "Open Notes and draw a car with the pencil",
             "Mere liye ek chhota sa mail likh do", "Now whisper: turn the volume down a little")

LEARN = re.compile(r"(?:please |can you )?(?:(?:learn|recogni[sz]e|know|teach you|train|set ?up|register|only listen to|listen only to|listen to only) (?:to )?my voice(?: only)?|"
                   r"(?:sirf |bas )?meri (?:hi )?aa?wa+z (?:pehchan\w*|yaad kar\w*|seekh\w*|suno?|sunna))[\s.!]*", re.I)
FORGET = re.compile(r"(?:please )?(?:(?:forget|delete|remove) my voice|listen to (?:everyone|everybody|anyone|all)(?: again)?|meri aa?wa+z (?:bhool ja\w*|hata\w*)|sab ki suno)[\s.!]*", re.I)


def _bar(seconds: float, whisper: bool) -> float:
    if whisper:
        return 0.25
    return 0.38 if seconds >= 2.2 else 0.34 if seconds >= 1.2 else 0.27


class Whose:
    def __init__(self, home: Path, embed=None):
        self._file, self._model, self._embed = home / "voice.json", home / "models" / MODEL, embed
        self._marks: dict[str, list] = {"loud": [], "soft": []}
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="whose")
        self._lock = threading.Lock()
        self.on, self.lessons = True, None  # lessons: what was read so far while learning
        self._load()

    @property
    def has_profile(self) -> bool:
        return self._file.exists()

    @property
    def known(self) -> bool:
        return self.on and bool(self._marks["loud"]) and (self._embed is not None or self._model.exists())

    @property
    def busy(self) -> bool:
        return self.known or self.lessons is not None

    def _load(self) -> None:
        try:
            kept = json.loads(self._file.read_text())
            self._marks = {k: [list(map(float, m)) for m in kept[k]] for k in ("loud", "soft")}
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def fetch(self) -> None:
        if self._embed is not None or self._model.exists():
            return
        self._model.parent.mkdir(parents=True, exist_ok=True)
        part = self._model.with_suffix(".part")
        with urllib.request.urlopen(URL, timeout=60) as res, part.open("wb") as out:  # noqa: S310 (a fixed https address)
            while chunk := res.read(1 << 18):
                out.write(chunk)
        if part.stat().st_size != SIZE:
            part.unlink()
            raise OSError("the download was not complete")
        part.rename(self._model)

    def _print(self, audio):
        """The voice as one row of numbers of length one."""
        import numpy as np

        with self._lock:
            if self._embed is None:
                import sherpa_onnx

                extractor = sherpa_onnx.SpeakerEmbeddingExtractor(sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(self._model), num_threads=2))

                def embed(sound):
                    stream = extractor.create_stream()
                    stream.accept_waveform(RATE, sound)
                    stream.input_finished()
                    return extractor.compute(stream)

                self._embed = embed
            row = np.asarray(self._embed(audio[:LONGEST]), dtype=np.float32)
        return row / max(float(np.linalg.norm(row)), 1e-9)

    def _like(self, row, kind: str) -> float:
        import numpy as np

        marks = self._marks[kind]
        if not marks:
            return -1.0
        mean = np.mean(np.asarray(marks, dtype=np.float32), axis=0)
        return float(row @ (mean / max(float(np.linalg.norm(mean)), 1e-9)))

    def mine(self, audio, seconds: float, whisper: bool = False) -> bool | None:
        """Whether this is the owner. None if that is not sure: nothing was learned, or it was too short to tell."""
        if not self.known or seconds < 0.3:
            return None
        row = self._print(audio)
        like = self._like(row, "loud")
        if like >= _bar(seconds, whisper) or self._like(row, "soft") >= 0.45:
            return True
        return None if seconds < 0.7 and like >= 0.15 else False

    def ask(self, pieces: list, seconds: float, whisper: bool = False) -> Future:
        import numpy as np

        audio = np.concatenate(pieces)
        return self._pool.submit(self.mine, audio, seconds, whisper)

    # ---- learning

    def begin(self) -> None:
        self.lessons = []

    def lesson(self, audio, seconds: float) -> str:
        """One sentence read aloud. Empty when it was good, or what to do instead."""
        if seconds < 1.0:
            return "That was too short. Read the whole sentence, please"
        row, soft = self._print(audio), len(self.lessons) == len(SENTENCES) - 1
        if not soft and self.lessons and max(float(row @ m) for m in self.lessons) < 0.4:
            return "That sounded like somebody else, or something is playing. Once more, please"
        self.lessons.append(row)
        if len(self.lessons) == len(SENTENCES):
            self._keep(self.lessons[:-1], self.lessons[-1:])
            self.lessons = None
        return ""

    def _keep(self, loud: list, soft: list) -> None:
        self._marks = {"loud": [[round(float(x), 5) for x in m] for m in loud], "soft": [[round(float(x), 5) for x in m] for m in soft]}
        self._file.parent.mkdir(parents=True, exist_ok=True)
        with writer(self._file, "w") as out:
            json.dump(self._marks, out)

    def forget(self) -> bool:
        had, self._marks, self.lessons = bool(self._marks["loud"]), {"loud": [], "soft": []}, None
        self._file.unlink(missing_ok=True)
        return had

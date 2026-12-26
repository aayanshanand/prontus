"""The microphone, without what the Mac itself is playing.

Apple's voice processing, the same as in a FaceTime call, takes the sound of the speakers out of what the microphone hears. So a
request is understood while music plays. If it does not work on this Mac, the plain microphone is used.

It is tried once in a process of its own, because a fault inside Apple's audio code would otherwise close the whole app.
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

RATE, PIECE = 16000, 640
TRIED = 3  # raise this to try again on every Mac after a change here


class Down:
    """Any rate and any piece size in, 16 kHz in pieces of 40 ms out. It keeps the ends, so there is no click between pieces."""

    def __init__(self, rate: float):
        import numpy as np

        self._step, self._at = rate / RATE, 0.0
        taps = np.arange(-31, 32)
        cut = min(0.45, 7200 / rate)
        kernel = np.sinc(2 * cut * taps) * np.hamming(63)
        self._kernel = (kernel / kernel.sum()).astype(np.float32)
        self._tail, self._left = np.zeros(62, np.float32), np.zeros(0, np.float32)
        self._last = np.zeros(1, np.float32)

    def __call__(self, audio) -> list:
        import numpy as np

        whole = np.concatenate([self._tail, audio])
        self._tail = whole[-62:]
        smooth = np.concatenate([self._last, np.convolve(whole, self._kernel, "valid")])
        points = np.arange(self._at, len(smooth) - 1, self._step)
        out = np.interp(points, np.arange(len(smooth)), smooth).astype(np.float32)
        self._at = (points[-1] + self._step if len(points) else self._at) - (len(smooth) - 1)
        self._last = smooth[-1:]
        out = np.concatenate([self._left, out])
        whole_pieces = len(out) // PIECE
        self._left = out[whole_pieces * PIECE:]
        return [out[i * PIECE:(i + 1) * PIECE] for i in range(whole_pieces)]


# Apple's voice unit is one unit for in and out, and refuses to start when the two sides differ. Which of these suits depends on
# the speakers and the microphone, so they are tried in turn and the one that worked is remembered.
WAYS = ("same rate", "input only", "output first", "as it is")


class ClearMic:
    """Open it like a file: `with ClearMic(on_piece): ...`"""

    way = WAYS[0]

    def __init__(self, on_piece: Callable, way: str = ""):
        self._on_piece, self._engine, self.pieces, self.way = on_piece, None, 0, way or ClearMic.way

    def __enter__(self) -> ClearMic:
        import AVFoundation
        import numpy as np

        engine = AVFoundation.AVAudioEngine.alloc().init()
        if self.way == "output first":
            engine.outputNode().setVoiceProcessingEnabled_error_(True, None)
        node = engine.inputNode()
        ok, error = node.setVoiceProcessingEnabled_error_(True, None)
        if not ok:
            raise OSError(f"voice processing is not available: {error}")
        kind = node.outputFormatForBus_(0)
        rate = float(kind.sampleRate())
        if rate < 8000:
            raise OSError("there is no microphone")
        if self.way in {"same rate", "output first"}:
            plain = AVFoundation.AVAudioFormat.alloc().initStandardFormatWithSampleRate_channels_(rate, 1)
            engine.connect_to_format_(engine.mainMixerNode(), engine.outputNode(), plain)
        elif self.way == "as it is":
            engine.mainMixerNode()
        try:  # turn the music down only while somebody speaks, and only a little
            node.setVoiceProcessingOtherAudioDuckingConfiguration_((True, 10))
        except Exception:
            pass
        down = Down(rate)

        def heard(buffer, when) -> None:
            try:
                size = int(buffer.frameLength())
                channel = buffer.floatChannelData()[0]
                audio = np.frombuffer(channel.as_buffer(size), dtype=np.float32, count=size).copy()
                for piece in down(audio):
                    self.pieces += 1
                    self._on_piece(piece)
            except Exception as e:  # an error must not reach Apple's audio thread
                self.error = str(e)

        self._heard = heard  # keep it alive while the engine runs
        node.installTapOnBus_bufferSize_format_block_(0, int(rate / 25), None, heard)
        engine.prepare()
        ok, error = engine.startAndReturnError_(None)
        if not ok:
            raise OSError(f"the microphone could not start: {error}")
        self._engine = engine
        return self

    def __exit__(self, *_) -> None:
        if self._engine is not None:
            self._engine.inputNode().removeTapOnBus_(0)
            self._engine.stop()
            self._engine = None


def works(home: Path) -> bool:
    """Whether the clear microphone works on this Mac. Found out once for each version of macOS, then remembered."""
    note = home / "mic.json"
    key = f"{platform.mac_ver()[0]} {TRIED}"
    try:
        known = json.loads(note.read_text())
        if known.get("key") == key:
            ClearMic.way = known.get("way") or WAYS[0]
            return bool(known.get("ok"))
    except (OSError, ValueError):
        pass
    try:
        done = subprocess.run([sys.executable, "-m", "prontus.mic"], capture_output=True, text=True, timeout=20)
        lines = done.stdout.strip().splitlines()
        found = json.loads(lines[-1]) if lines else {"ok": False, "why": done.stderr[-400:]}
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        found = {"ok": False, "why": str(e)[:400]}
    if "No module" in str(found.get("why")):
        return False  # not installed yet, so ask again next time
    try:
        note.write_text(json.dumps({**found, "key": key}))
    except OSError:
        pass
    ClearMic.way = found.get("way") or WAYS[0]
    return bool(found.get("ok"))


def main() -> int:
    import numpy as np

    why = []
    for way in WAYS:
        loud, lock = [], threading.Lock()

        def on_piece(piece, loud=loud, lock=lock) -> None:
            with lock:
                loud.append(float(np.sqrt(np.mean(piece * piece))))

        try:
            with ClearMic(on_piece, way) as mic:
                time.sleep(1.5)
                error = getattr(mic, "error", "")
            if len(loud) >= 20:
                print(json.dumps({"ok": True, "way": way, "pieces": len(loud),
                                  "loudest": round(max(loud), 5), "why": "; ".join(why)}))
                return 0
            why.append(f"{way}: {len(loud)} pieces {error}")
        except Exception as e:
            why.append(f"{way}: {str(e)[:170]}")
    print(json.dumps({"ok": False, "why": " | ".join(why)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

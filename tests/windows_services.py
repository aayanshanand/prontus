"""Interactive Windows service checks. Only synthesized speech and generated test images are used.

No internet access unless --cloud is explicitly supplied. That flag uses the configured providers
and may incur API charges. It cannot transmit the desktop, microphone or OCR history.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import re
import shutil
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from prontus import config, live, sight, whose, windows_ai, windows_keys, windows_screen
from prontus.backends import make
from prontus.types import Rect


def pattern():
    image = Image.new("RGB", (960, 540), "white")
    ImageDraw.Draw(image).text((480, 270), "742", anchor="mm", fill="black", font=ImageFont.truetype("arial.ttf", 172))
    stream = io.BytesIO()
    image.save(stream, format="JPEG")
    return image, stream.getvalue()


def wait(condition, seconds=12):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise TimeoutError("Service check timed out")
        time.sleep(0.05)


def ocr():
    image, _ = pattern()
    assert "742" in " ".join(asyncio.run(windows_screen.recognize(image)))
    reader = windows_screen.Reader(make())
    sample = sight.Frame(image.convert("L").resize((96, 60)).tobytes(), Rect(0, 0, *image.size), image)
    reader._rests = lambda: False
    reader.grab = lambda: (sample, "Test", "Generated sample")
    try:
        reader.start()
        wait(lambda: reader.recent("what happened earlier", "", ""))
        assert "742" in reader.recent("what happened earlier", "", "")[0]
    finally:
        reader.stop()
    assert not reader.moments
    print("PASS Windows OCR, continuous reading, retrieval and stop")


def speaker():
    from real_windows import speech

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "models").mkdir()
        shutil.copyfile(config.HOME / "models" / whose.MODEL, folder / "models" / whose.MODEL)
        owner = whose.Whose(folder)
        owner.begin()
        for phrase in whose.SENTENCES:
            sound = speech(folder, phrase)
            retry = owner.lesson(sound, len(sound) / whose.RATE)
            assert not retry, retry
        check = whose.Whose(folder)
        sample = speech(folder, "Open the calculator and show my recent reminders.")
        assert check.known and check.mine(sample, len(sample) / whose.RATE)
        assert check.forget() and not check.has_profile
        print("PASS 8 synthetic speaker samples, profile reload, match and deletion")


class LocalSocket:
    waiting = 0

    def __init__(self, url, receive, closed):
        self.receive = receive
        self.closed = closed

    def send(self, text):
        data = json.loads(text)
        if "setup" in data:
            assert "tools" not in data["setup"]
            self.receive('{"setupComplete":{}}')
        elif "video" in data["realtimeInput"]:
            self.image = Image.open(io.BytesIO(base64.b64decode(data["realtimeInput"]["video"]["data"])))
        elif "text" in data["realtimeInput"]:
            result = " ".join(asyncio.run(windows_screen.recognize(self.image)))
            self.receive(json.dumps({"serverContent": {"outputTranscription": {"text": result}, "turnComplete": True}}))

    def close(self):
        self.closed(live.Closed(1000))


def streaming(key=None, desktop=False):
    image, jpeg = pattern()
    replies, errors = [], []

    def tell(kind, text):
        if kind == "told":
            replies.append(text)
        if kind == "off":
            errors.append(text)

    class Synthetic(windows_screen.WindowLive):
        def picture(self):
            return sight.View(jpeg, 1.0, (0, 0), image.size, bytes(5760), "Generated sample")

    if desktop and key:
        raise ValueError("Desktop test is local only")
    target = "desktop" if desktop else (-1, -1)
    factory = windows_screen.WindowLive if desktop else Synthetic
    with (patch.object(windows_screen, "current", return_value=(-1, -1)),
          patch.object(windows_screen, "resting", return_value=False),
          patch.object(windows_screen, "desktop_allowed", return_value=True),
          patch.object(windows_screen.ImageGrab, "grab", side_effect=lambda **kw: image.copy())):
        session = factory(key or "test", make(), target, tell, config.load().live_model,
                          connect=live.Socket if key else LocalSocket)
        try:
            session.start()
            wait(lambda: session.last_frame or errors, 30)
            if errors:
                raise RuntimeError("Live setup failed. Check model, credentials and quota.")
            if key:
                wait(lambda: session._socket.waiting == 0)
                time.sleep(1)  # Give the realtime service one full video interval before asking.
            session.send_question("Which three digits are visible? Reply only with the digits.")
            wait(lambda: replies or errors, 45)
            if not replies:
                raise RuntimeError("Live closed before a complete reply.")
            words = re.sub(r"[^a-z0-9]", "", replies[-1].lower())
            assert any(x in words for x in ("742", "sevenfourtwo", "sevenhundredfortytwo", "sevenhundredandfortytwo")), replies[-1][:100]
        finally:
            session.stop()
        print("PASS Gemini Live" if key else "PASS local Live transport", "with generated frame and reply")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cloud", action="store_true")
    args = parser.parse_args()
    if args.cloud:
        failures = []
        for provider in ("OpenAI", "Gemini"):
            key = windows_keys.read(provider)
            if not key:
                failures.append(provider + " missing key")
                continue
            try:
                if provider == "OpenAI":
                    text = windows_ai.answer(provider, key, "Return only the three digits shown.", pattern()[1])
                    assert "742" in text
                    print("PASS OpenAI image and text")
                else:
                    streaming(key)
            except Exception as exc:
                failures.append(provider + " " + type(exc).__name__)
                if isinstance(exc, (AssertionError, RuntimeError, windows_ai.ActionFailed)):
                    print(provider, str(exc)[:120])
        if failures:
            raise SystemExit(", ".join(failures))
    else:
        ocr()
        streaming()
        streaming(desktop=True)
        speaker()

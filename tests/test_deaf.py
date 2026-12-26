"""A microphone that goes quiet is noticed and opened again, and a dead live line does not swallow what was said."""

import threading
import time

import numpy as np
import pytest

from prontus import voice


class Mic:
    """Gives sound for a moment, then nothing, like a microphone whose headphones were pulled out."""

    def __init__(self, on_piece, opened, dies):
        self._on, self._opened, self._dies, self._over = on_piece, opened, dies, threading.Event()

    def __enter__(self):
        self._opened.append(time.monotonic())
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def _run(self):
        end = time.monotonic() + (0.1 if self._dies else 60)
        while not self._over.is_set():
            if time.monotonic() < end:
                self._on(np.full(640, 1e-4, np.float32))
            elif self._dies == "zeros":
                self._on(np.zeros(640, np.float32))
            time.sleep(0.01)

    def __exit__(self, *_):
        self._over.set()


def until(ok, seconds=4.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not ok():
        time.sleep(0.01)
    return ok()


def ear(monkeypatch, dies):
    clear, plain = [], []
    monkeypatch.setattr(voice, "SILENT", 0.15)
    monkeypatch.setattr(voice, "first_in_line", lambda: None)
    monkeypatch.setattr(voice, "ClearMic", lambda on: Mic(on, clear, dies))
    one = voice.Listener(None, on_partial=lambda t: None, on_final=lambda t: None, is_quick=lambda t: False, clear=lambda: True)
    monkeypatch.setattr(one, "_plain_mic", lambda again: Mic(one._hear_clear, plain, ""))
    return one, clear, plain


def test_a_microphone_that_stops_is_replaced(monkeypatch):
    for dies in ("nothing", "zeros"):
        one, clear, plain = ear(monkeypatch, dies)
        one.toggle()
        assert until(lambda plain=plain: plain), dies
        assert len(clear) == 1 and one.listening and one.plain and not one.clear
        time.sleep(0.5)
        assert len(plain) == 1, "a working one is left alone"
        one.toggle()


def test_a_broken_line_does_not_stop_the_ears(monkeypatch):
    one, *_ = ear(monkeypatch, "")

    def broken(piece):
        raise RuntimeError("closed")

    one.tap = broken
    one._hear_clear(np.ones(640, np.float32))
    assert one._audio.qsize() == 1 and one.tap is None


def test_what_the_live_line_missed_is_known():
    pytest.importorskip("AppKit")
    from prontus.sharing import Sharing

    share = Sharing.__new__(Sharing)
    share._live = type("Live", (), {"on": True, "answered": 100.0})()
    assert share.missed(101.0) and not share.missed(99.0)
    share._live = None
    assert share.missed(0.0)

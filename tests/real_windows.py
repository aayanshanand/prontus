"""Exercise the Windows UI. Pass --voice to use local SAPI speech and the installed offline model.

No live microphone, desktop recording or external click targets are used. Only this app's own
window is photographed. Run from an interactive desktop for the optional --capture check.
"""
from __future__ import annotations

import argparse
import io
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path
from unittest.mock import patch


def wait(app, condition, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition():
        app.processEvents()
        if time.monotonic() > deadline:
            raise TimeoutError("No response from Windows UI")
        time.sleep(0.02)


def dashboard_check(app, window):
    from prontus.memory import Lessons

    dashboard = window.dashboard
    assert dashboard.isVisible()
    assert dashboard.profile.isOffTheRecord()
    assert [a.text() for a in window.menu.actions()] == [
        "Open Prontus…", "Show or hide the bar", "Microphone on or off", "Share my screen and talk",
        "Small icon", "Wide bar", "Speak replies", "Start at login", "Quit Prontus",
    ]
    pages = {"home": "What should I do", "history": "History", "teach": "What it knows about you",
             "guide": "How to get the most", "apps": "It found", "models": "Most requests", "settings": "General"}
    for page, phrase in pages.items():
        if page != "home":
            dashboard.tell({"open": page})
        results = []
        deadline = time.monotonic() + 55
        while not results or phrase not in results[-1]:
            if time.monotonic() >= deadline:
                raise AssertionError("Failed to render " + page)
            dashboard.page().runJavaScript("document.querySelector('main')?.innerText || ''", results.append)
            app.processEvents()
            time.sleep(.05)
    lesson = {"say": "start writing", "means": "open Notepad"}
    desk = dashboard.desk
    assert "error" not in desk.call("add_command", lesson)
    assert Lessons(window.engine.lessons.path).means(lesson["say"]) == lesson["means"]
    desk.call("forget_command", {"say": lesson["say"]})
    assert not Lessons(window.engine.lessons.path).means(lesson["say"])
    desk.do_test()
    wait(app, lambda: (window.cfg.home / "test.json").is_file() and desk._report, 30)
    assert desk._report["total"] == desk._report["right"] > 0
    dashboard.hide()
    window.floating.mode(True)
    assert window.floating.isVisible() and window.floating.width() == 56
    window.floating.mode(False)
    assert window.floating.width() == 600
    window.floating.answer("Prontus", "Generated response")
    assert window.floating.card.isVisible() and window.floating.reply.toPlainText() == "Generated response"
    window.floating.hide()
    from unittest.mock import Mock

    from PySide6.QtCore import QTimer

    from prontus.types import Rect, Step

    step = Step("point", label="Sample")
    window.floating.highlight(step, Rect(140, 180, 80, 45))
    assert window.floating.target.isVisible()
    window.floating.target.hide()
    done, result = threading.Event(), []
    QTimer.singleShot(100, window.stop)
    window.floating.ask("Generated test", step, done, result)
    assert done.is_set() and result == [False]
    with patch.object(window, "talk") as talk:
        window.live = Mock(on=True, view=Mock(app="Sample"), last_frame=1, talking=False)
        window.hands_free = window.listen_next = True
        window.indicators()
        talk.assert_called_once()
        window.stop()
        assert not window.hands_free and not window.live and not window.listening
    print("PASS self-test report, pointer overlay, approval cancellation and hands-free stop")
    print("PASS seven dashboard pages, local teaching, tray actions, mini icon, wide bar and reply card")


def speech(folder, phrase="Open Notepad"):
    import numpy as np
    import win32com.client

    path = folder / "test.wav"
    stream = win32com.client.Dispatch("SAPI.SpFileStream")
    stream.Format.Type = 18  # mono 16 kHz 16-bit
    stream.Open(str(path), 3, False)
    speaker = win32com.client.Dispatch("SAPI.SpVoice")
    speaker.AudioOutputStream = stream
    speaker.Speak(phrase)
    stream.Close()
    with wave.open(str(path)) as source:
        assert source.getframerate() == 16000
        return np.frombuffer(source.readframes(source.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def listen(app, window, folder):
    import numpy as np

    from prontus import windows_voice

    samples = np.pad(speech(folder), (6400, 48000))

    class Input:
        def __init__(self, callback):
            self.callback = callback

        def __enter__(self):
            def feed():
                for i in range(0, len(samples) - 640, 640):
                    if not window.listener.listening:
                        return
                    self.callback(samples[i:i+640])
                    time.sleep(0.04)

            threading.Thread(target=feed, daemon=True).start()
            return self

        def __exit__(self, *exc):
            pass

    with patch.object(windows_voice, "microphone", Input):
        window.mic.click()
        wait(app, lambda: not window.loading and not window.listening, 90)
        text = window.entry.text().lower()
        assert "open" in text and "notepad" in text.replace(" ", ""), (text, window.status.text())
        assert not window.busy and not window.listener.listening
        print("PASS offline speech to reviewed request", text)


def recording(folder):
    """Keep the production encoder and stop path, substituting a synthetic video input."""
    import subprocess

    from prontus.backends import windows_desktop as desktop

    create = subprocess.Popen

    def generated(args, **kwargs):
        if "-version" in args:
            return create(args, **kwargs)
        assert args[args.index("-i") + 1] == "desktop"
        args[args.index("-f"):args.index("-an")] = ["-re", "-f", "lavfi", "-i", "testsrc=size=320x200:rate=15"]
        return create(args, **kwargs)

    output = folder / "test.mp4"
    recorder = desktop.Recorder()
    with patch.object(desktop, "destination", return_value=output), patch.object(subprocess, "Popen", generated):
        try:
            recorder.start()
            time.sleep(1.5)
        finally:
            recorder.stop()
        assert output.read_bytes()[4:8] == b"ftyp" and output.stat().st_size > 1024
        print("PASS recording and MP4 finalization with synthetic frames")


def main():
    if sys.platform != "win32":
        raise SystemExit("Run this test on Windows")
    parser = argparse.ArgumentParser()
    parser.add_argument("--voice", action="store_true")
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    import uiautomation as ui
    from PIL import Image
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon

    from prontus import cli, config
    from prontus.windows_bar import Window

    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        recording(home)
        cfg = config.replace(config.load(), home=home, planner="none", speak=False, keys={})
        if args.voice:
            import shutil

            shutil.copytree(config.HOME / "models", home / "models")
        engine = cli._engine(cfg, lambda *_: False, planner=False)
        from prontus.windows_diary import Diary

        engine.backend.diary = Diary(home)
        window = Window(engine, cfg)
        try:
            window.reveal()
            wait(app, window.isVisible)
            app.processEvents()
            assert not window.windowIcon().isNull()
            assert window.tray.isVisible() and window.tray.contextMenu()
            window.hide()
            window.activate_tray(QSystemTrayIcon.Trigger)
            dashboard_check(app, window)
            window.reveal()
            assert window.grab().width() >= 690
            print("PASS command window, tray menu, icon and restore")
            if args.capture:
                hwnd = int(window.winId())
                ui.ControlFromHandle(hwnd).SetFocus()
                wait(app, lambda: ui.GetForegroundWindow() == hwnd)
                data, scale, _ = engine.backend.screenshot(320)
                assert ui.GetForegroundWindow() == hwnd
                image = Image.open(io.BytesIO(data))
                assert image.width == 320 and scale >= 1 and image.convert("L").getextrema()[1] > 100
                print("PASS foreground window capture and scaling")
            if args.voice:
                window.hide()
                with patch.object(window, "reveal"):
                    listen(app, window, home)
            # Exercise the real parser and engine but intercept the launch at the OS boundary.
            with patch.object(engine.backend, "perform") as act, patch.object(engine, "_after"):
                if not args.voice:
                    window.entry.setText("open Notepad")
                window.go.click()
                wait(app, lambda: not window.busy)
                assert act.call_count == 1, window.status.text()
                step = act.call_args.args[0]
                assert (step.kind, step.text) == ("open", "Notepad")
                assert not window.entry.text()
                print("PASS request dispatch, worker and return to idle")
        finally:
            window.quit()
            engine.recall._db.close()


if __name__ == "__main__":
    main()

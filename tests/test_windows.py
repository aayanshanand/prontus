"""Windows integration boundary. No live keystrokes, clicks or launches in CI."""
import sys
from types import SimpleNamespace

import pytest

from prontus import backends, confirm
from prontus.backends.base import ActionFailed
from prontus.types import Element, Snapshot, Step

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows UI Automation")


@pytest.fixture
def desktop(monkeypatch):
    from prontus.backends import windows as win

    backend = backends.make()
    assert isinstance(backend, win.WindowsBackend)
    monkeypatch.setattr(win.ui, "GetForegroundWindow", lambda: 10)
    return win, backend


@pytest.mark.parametrize("step", [
    Step("url", text="file:///C:/Windows/System32/calc.exe"),
    Step("url", text="javascript:alert(1)"),
    Step("open", text="notepad.exe /evil"),
    Step("run", text="echo hello"),
    Step("press", keys="win+r"),
])
def test_unsupported_actions_fail_closed(desktop, monkeypatch, step):
    win, backend = desktop
    monkeypatch.setattr(win.os, "startfile", lambda *_: pytest.fail("unexpected URL"))
    monkeypatch.setattr(win.subprocess, "Popen", lambda *_: pytest.fail("unexpected process"))
    monkeypatch.setattr(backend, "glance", lambda: Snapshot("Test", elements=[Element(0, "field", "", focused=True)]))
    with pytest.raises(ActionFailed):
        backend.perform(step, None)


def test_password_and_focus_change_stop_input(desktop, monkeypatch):
    win, backend = desktop
    sent = []
    focus = SimpleNamespace(IsPassword=False, GetRuntimeId=lambda: [1])
    other = SimpleNamespace(IsPassword=False, GetRuntimeId=lambda: [2])
    field = Element(0, "field", "", focused=True, handle=focus)
    view = Snapshot("Test", elements=[field], secure_input=True)
    monkeypatch.setattr(backend, "glance", lambda: view)
    monkeypatch.setattr(win.ui, "SendUnicodeChar", lambda c: sent.append(c) or 1)
    with pytest.raises(ActionFailed):
        backend.perform(Step("type", text="secret"), None)
    assert sent == []
    view.secure_input = False
    controls = iter([focus, other])
    monkeypatch.setattr(win.ui, "GetFocusedControl", lambda: next(controls))
    with pytest.raises(ActionFailed, match="focus changed"):
        backend.perform(Step("type", text="{Enter}"), None)
    assert sent == ["{"]


def test_confirmation_defaults_to_no(desktop, monkeypatch):
    win, _ = desktop
    answers = iter([0, 7, 6])

    def message_box(owner, text, title, flags):
        assert flags & 0x100
        return next(answers)

    monkeypatch.setattr(win.ctypes.windll.user32, "MessageBoxW", message_box)
    assert [confirm.dialog("check", Step("press", keys="return")) for _ in range(3)] == [False, False, True]


def test_ctrl_shortcut_releases_modifier_on_error(desktop, monkeypatch):
    win, _ = desktop
    events = []
    monkeypatch.setattr(win.ui, "PressKey", lambda key, wait: events.append(key))
    monkeypatch.setattr(win.ui, "ReleaseKey", lambda key, wait: events.append(-key))

    def fail(*args):
        raise OSError

    monkeypatch.setattr(win.ui, "SendKey", fail)
    with pytest.raises(OSError):
        win._press("cmd+c")
    assert events == [17, -17]

@pytest.mark.parametrize("view", [
    Snapshot("Bitwarden"), Snapshot("Browser", "InPrivate"), Snapshot("Notepad", secure_input=True),
    Snapshot("Test", elements=[Element(0, "field", "", secure=True)]),
])
def test_windows_capture_refuses_sensitive_views(desktop, monkeypatch, view):
    win, backend = desktop
    monkeypatch.setattr(backend, "glance", lambda: view)
    monkeypatch.setattr(win.desktop.ImageGrab, "grab", lambda **kw: pytest.fail("unexpected screenshot"))
    with pytest.raises(ActionFailed):
        backend.screenshot()
    with pytest.raises(ActionFailed):
        backend.perform(Step("system", text="screenshot"), None)


def test_windows_capture_scale_and_focus_change(desktop, monkeypatch):
    win, backend = desktop
    screen = win.desktop
    monkeypatch.setattr(backend, "glance", lambda: Snapshot("Test"))
    monkeypatch.setattr(screen.USER, "IsIconic", lambda _: False)
    box = SimpleNamespace(left=-100, top=120)
    monkeypatch.setattr(win.ui, "GetForegroundControl", lambda: SimpleNamespace(BoundingRectangle=box))
    monkeypatch.setattr(screen.ImageGrab, "grab", lambda window: screen.Image.new("RGB", (800, 600)))
    jpeg, scale, origin = backend.screenshot(400)
    assert jpeg.startswith(b"\xff\xd8") and scale == 2 and origin == (-100, 120)
    windows = iter([10, 10, 11])
    monkeypatch.setattr(win.ui, "GetForegroundWindow", lambda: next(windows))
    with pytest.raises(ActionFailed, match="changed"):
        backend.screenshot()


def test_record_cancel_never_starts_encoder(desktop, monkeypatch):
    win, backend = desktop
    monkeypatch.setattr(backend, "glance", lambda: Snapshot("Test"))
    monkeypatch.setattr(win.desktop.USER, "MessageBoxW", lambda *_: 7)
    backend.recorder = SimpleNamespace(start=lambda: pytest.fail("unexpected recording"))
    with pytest.raises(ActionFailed, match="cancelled"):
        backend.perform(Step("system", text="record on"), None)


@pytest.mark.parametrize("name", ["../overwrite.txt", "C:escape.txt", "aux.txt", "data:stream.txt", "start.exe"])
def test_unsafe_document_names(desktop, name):
    win, _ = desktop
    with pytest.raises(ActionFailed):
        win.desktop.make_file(name, "test")


def test_windows_hotkeys():
    from prontus.windows_shell import hotkey

    assert hotkey("ctrl+alt+m") == (0x4003, ord("M"))
    assert hotkey("ctrl+alt+.") == (0x4003, 190)
    with pytest.raises(ValueError):
        hotkey("shift+m")


def test_shell_does_not_inherit_bash_startup_file(tmp_path, monkeypatch):
    from prontus import shell

    script = tmp_path / "env.sh"
    script.write_text("echo unexpected")
    monkeypatch.setenv("BASH_ENV", str(script))
    assert shell.run("echo hello", lambda: False) == (True, "hello")


def test_diary_persists_and_delivers_once(tmp_path):
    from datetime import datetime, timedelta

    from prontus.windows_diary import Diary

    diary = Diary(tmp_path)
    now = datetime.now()
    diary.remind("first", now - timedelta(seconds=1))
    diary.remind("untimed", None)
    diary.add_event("meeting", now, 30)
    reopened = Diary(tmp_path)
    assert reopened.events(0)[0][2] == "meeting"
    assert reopened.due() == ["first", "meeting"]
    assert diary.due() == []
    assert diary.pending() == ["untimed"]


def test_windows_credentials_round_trip(monkeypatch):
    from prontus import windows_keys as keys

    store = {}

    def write(data, flags):
        value = data["CredentialBlob"]
        assert isinstance(value, str)
        store[data["TargetName"]] = {"CredentialBlob": value.encode("utf-16-le")}

    monkeypatch.setattr(keys.win32cred, "CredWrite", write)
    monkeypatch.setattr(keys.win32cred, "CredRead", lambda name, kind: store[name])
    monkeypatch.setattr(keys.win32cred, "CredDelete", lambda name, kind: store.pop(name))
    keys.save("Gemini", "temporary-sample")
    assert keys.read("Gemini") == "temporary-sample"
    keys.save("Gemini", "")
    assert not store


@pytest.mark.parametrize("provider", ["Gemini", "OpenAI"])
def test_explicit_question_has_no_ambient_context(monkeypatch, provider):
    import io
    import json

    from prontus import windows_ai

    def respond(request, timeout):
        assert "temporary-sample" not in request.full_url
        data = json.loads(request.data)
        if provider == "Gemini":
            assert data["contents"] == [{"parts": [{"text": "example"}]}]
            return io.BytesIO(b'{"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}')
        assert not data["store"]
        assert data["input"][0]["content"] == [{"type": "input_text", "text": "example"}]
        return io.BytesIO(b'{"output":[{"content":[{"type":"output_text","text":"ok"}]}]}')

    monkeypatch.setattr(windows_ai.urllib.request, "urlopen", respond)
    assert windows_ai.answer(provider, "temporary-sample", "example") == "ok"


def test_live_only_sends_selected_window(monkeypatch):
    from prontus import live, windows_screen

    sent = []
    monkeypatch.setattr(live.Live, "_send", lambda *args: sent.append(args[1]))
    monkeypatch.setattr(windows_screen, "resting", lambda _: False)
    session = windows_screen.WindowLive("sample", object(), (1, 10), lambda *_: None, "test")
    assert "tools" not in session._setup()
    for current in [(1, 11), (2, 10), (1, 10)]:
        monkeypatch.setattr(windows_screen, "current", lambda identity=current: identity)
        session._send("audio", b"", "audio/pcm")
        session._send("video", b"", "image/jpeg")
    assert sent == ["video"]
    session._over.set()
    session._send("video", b"", "image/jpeg")
    assert sent == ["video"]


def test_windows_dashboard_uses_local_resources():
    from prontus.windows_dashboard import page

    content = page("<script>blocked</script>")
    assert "default-src 'none'" in content and "<script>blocked</script>" not in content
    assert "Tell your PC what to do" in content and 'window.prompt("desk", text)' in content
    assert "Start when you log in" in content and "Keep sharing on" not in content
    assert "select,select.box,option,optgroup{background-color:#262b2c;color:#eef3f2}" in content


@pytest.mark.parametrize("reason, expected", [
    ({"type": "insufficient_quota", "code": "credit_balance_exhausted"}, "credits"),
    ({"type": "rate_limit_error"}, "12 seconds"),
])
def test_provider_limits_are_distinct(monkeypatch, reason, expected):
    import io
    import json
    import urllib.error

    from prontus import windows_ai

    def reject(request, timeout):
        error = io.BytesIO(json.dumps({"error": reason}).encode())
        raise urllib.error.HTTPError(request.full_url, 429, "Unavailable", {"Retry-After": "12"}, error)

    monkeypatch.setattr(windows_ai.urllib.request, "urlopen", reject)
    with pytest.raises(windows_ai.Unavailable, match=expected):
        windows_ai.answer("OpenAI", "sample", "hello")


def test_desktop_capture_requires_explicit_choice_and_rechecks_before_send(monkeypatch):
    from PIL import Image

    from prontus import live
    from prontus import windows_screen as screen

    captured, sent = [], []

    def sample(**options):
        captured.append(options)
        return Image.new("RGB", (2560, 1440), "white")

    monkeypatch.setattr(screen.ImageGrab, "grab", sample)
    monkeypatch.setattr(screen, "current", lambda: (10, 20))
    monkeypatch.setattr(screen, "desktop_allowed", lambda _: True)
    monkeypatch.setattr(live.Live, "_send", lambda *args: sent.append(args[1]))
    with pytest.raises(ValueError):
        screen.WindowLive("sample", object(), None, lambda *_: None, "test")
    session = screen.WindowLive("sample", object(), "desktop", lambda *_: None, "test")
    view = session.picture()
    assert view.app == "All displays" and view.size == (1280, 720)
    assert captured == [{"all_screens": True, "include_layered_windows": True}]
    session._send("video", view.jpeg, "image/jpeg")
    monkeypatch.setattr(screen, "desktop_allowed", lambda _: False)
    assert session.picture() is None
    session._send("video", view.jpeg, "image/jpeg")
    assert sent == ["video"] and len(captured) == 1
    session._over.set()
    assert session.picture() is None


@pytest.mark.parametrize("command", ["sleep", "wifi off", "wifi on", "restart", "shut down", "log out"])
def test_windows_session_actions_cancel_by_default(desktop, monkeypatch, command):
    win, backend = desktop
    monkeypatch.setattr(win.desktop, "USER", SimpleNamespace(MessageBoxW=lambda *_: 7))
    monkeypatch.setattr(win.desktop.subprocess, "run", lambda *_a, **_k: pytest.fail("unexpected power action"))
    with pytest.raises(ActionFailed, match="Cancelled"):
        win.desktop.control(backend, command)


def test_opt_in_outlook_calendar_does_not_invite_or_move_reminders(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from datetime import datetime, timedelta
    from unittest.mock import Mock

    from prontus import windows_diary as wd

    app = Mock()
    items = app.GetNamespace.return_value.GetDefaultFolder.return_value.Items
    when = datetime.now().replace(hour=11, minute=0)
    items.Restrict.return_value = [
        SimpleNamespace(Subject="Example", Start=when, End=when + timedelta(minutes=30), AllDayEvent=False)
    ]
    monkeypatch.setattr(wd, "outlook", lambda: nullcontext(app))
    diary = wd.Diary(tmp_path)
    assert diary.events(0) == []
    app.GetNamespace.assert_not_called()
    diary.outlook = True
    assert diary.events(0)[0][2] == "Example"
    assert diary.add_event("Practice", when, 30)
    appointment = app.CreateItem.return_value
    appointment.Save.assert_called_once()
    appointment.Send.assert_not_called()
    assert appointment.Duration == 30
    diary.remind("On this PC", None)
    assert diary.pending() == ["On this PC"]
    app.CreateItem.assert_called_once_with(1)


@pytest.mark.parametrize("verified", [None, True, False])
def test_streaming_captions_respect_speaker_check(monkeypatch, verified):
    import queue
    import threading
    from contextlib import contextmanager
    from unittest.mock import Mock

    from prontus import windows_voice as speech

    events = queue.Queue()
    rec = Mock()
    rec.is_ready.return_value = False
    rec.get_result.return_value = "open notepad"
    monkeypatch.setattr(speech.voice, "make_recognizer", lambda *_: rec)

    class Level:
        loud = 1
        whisper = False

        def __call__(self, frame):
            self.begins = self.voice = bool(frame[0])
            return frame

    @contextmanager
    def fake_input(feed):
        for value in [1] * 16 + [0] * 20:
            feed([value] * 640)
        yield
        during_capture.append(rec.create_stream.called)

    during_capture = []
    monkeypatch.setattr(speech.voice, "Lift", Level)
    monkeypatch.setattr(speech, "microphone", fake_input)
    cfg = SimpleNamespace(home=None, language="english", mic_silence=0.5)
    owner = SimpleNamespace(busy=False, on=True, has_profile=True, lessons=None,
                            known=True, mine=lambda *_: verified)
    listener = speech.Dictation(cfg, [], events, None if verified is None else owner)
    listener.run(42, threading.Event())
    kinds = [kind for kind, _, token in events.queue if token == 42]
    assert during_capture == [verified is None]
    if verified is False:
        rec.create_stream.assert_not_called()
        assert kinds[-1] == "error"
        assert "partial" not in kinds and "heard" not in kinds
    else:
        rec.create_stream.return_value.input_finished.assert_called_once()
        assert kinds[-1] == "heard"
        assert (kinds.index("partial") < kinds.index("decoding")) == (verified is None)

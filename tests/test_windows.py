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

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

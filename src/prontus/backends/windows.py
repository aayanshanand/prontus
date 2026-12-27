"""Windows desktop actions using UI Automation. No command strings or clipboard."""
from __future__ import annotations

import ctypes
import os
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import psutil
import uiautomation as ui

from prontus.backends.base import ActionFailed
from prontus.types import Element, Rect, Snapshot, Step

SYSTEM = Path(os.environ["SYSTEMROOT"])
APPS = {
    "Notepad": SYSTEM / "System32/notepad.exe",
    "Calculator": SYSTEM / "System32/calc.exe",
    "File Explorer": SYSTEM / "explorer.exe",
    "Paint": SYSTEM / "System32/mspaint.exe",
}
for folder in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
    if base := os.environ.get(folder):
        for app, relative in (
            ("Google Chrome", "Google/Chrome/Application/chrome.exe"),
            ("Microsoft Edge", "Microsoft/Edge/Application/msedge.exe"),
            ("Firefox", "Mozilla Firefox/firefox.exe"),
            ("Notepad++", "Notepad++/notepad++.exe"),
            ("Visual Studio Code", "Programs/Microsoft VS Code/Code.exe"),
        ):
            if (Path(base) / relative).is_file():
                APPS.setdefault(app, Path(base) / relative)

PACKAGES = {name: f"Microsoft.{app}_8wekyb3d8bbwe" for name, app in (
    ("Calculator", "WindowsCalculator"), ("Notepad", "WindowsNotepad"), ("Paint", "Paint"),
)}


def _package(name):
    package = PACKAGES.get(name)
    if package and (Path(os.environ["LOCALAPPDATA"]) / "Packages" / package).is_dir():
        return package
    return None


NAMES = {
    "calculatorapp": "Calculator", "calculator": "Calculator", "explorer": "File Explorer",
    "mspaint": "Paint", "msedge": "Microsoft Edge", "chrome": "Google Chrome",
    "firefox": "Firefox", "notepad": "Notepad", "code": "Visual Studio Code",
}
ROLES = {"Button": "button", "Hyperlink": "link", "Edit": "field", "Document": "field",
         "CheckBox": "checkbox", "MenuItem": "menu item", "TabItem": "tab", "Text": "text"}
KEYS = {"return": 13, "enter": 13, "tab": 9, "esc": 27, "escape": 27, "space": 32,
        "backspace": 8, "left": 37, "up": 38, "right": 39, "down": 40}


def _owner(window):
    owner = window
    if window.ClassName == "ApplicationFrameWindow":
        owner = next((c for c in window.GetChildren() if c.ClassName == "Windows.UI.Core.CoreWindow"), window)
    process = Path(psutil.Process(owner.ProcessId).name()).stem
    if process.lower() == "explorer" and window.ClassName != "CabinetWClass":
        return owner, "Windows Desktop"
    return owner, NAMES.get(process.lower(), process)


def _element(control, index):
    secure = control.IsPassword
    role = ROLES.get(control.ControlTypeName.removesuffix("Control"), "other")
    box = control.BoundingRectangle
    return Element(index, role, "" if secure else control.Name[:300],
                   Rect(box.left, box.top, box.right - box.left, box.bottom - box.top),
                   enabled=control.IsEnabled, focused=control.HasKeyboardFocus, secure=secure,
                   pressable=role in {"button", "link", "menu item"}, handle=control)


def _press(keys):
    chord = keys.lower().replace("cmd+", "ctrl+")
    if chord in KEYS:
        ui.SendKey(KEYS[chord])
    elif chord in {"ctrl+" + c for c in "acvxyzftnlsw"}:
        try:
            ui.PressKey(17, 0)
            ui.SendKey(ord(chord[-1].upper()), 0)
        finally:
            ui.ReleaseKey(17, 0)
    else:
        raise ActionFailed(f"Unsupported Windows shortcut: {keys}")


class WindowsBackend:
    def interrupted(self):
        return False

    def apps(self):
        return [name for name, path in APPS.items() if path.is_file() or _package(name)]

    def glance(self):
        try:
            hwnd = ui.GetForegroundWindow()
            window = ui.GetForegroundControl()
            owner, app = _owner(window)
            focus = ui.GetFocusedControl()
            elements = [_element(focus, 0)] if focus and focus.ProcessId == owner.ProcessId else []
            if not hwnd or hwnd != ui.GetForegroundWindow():
                return Snapshot("", secure_input=True)
            return Snapshot(app, window.Name, elements,
                            dialog=window.ClassName == "#32770", secure_input=not elements or elements[0].secure)
        except Exception:
            # Apps can close or deny UI Automation access at any time.
            return Snapshot("", secure_input=True)

    def snapshot(self):
        hwnd = ui.GetForegroundWindow()
        view = self.glance()
        view.partial = True
        if view.secure_input:
            return view
        try:
            pending = [ui.GetForegroundControl()]
            end = time.monotonic() + 1
            for _ in range(200):
                if not pending or self.interrupted() or time.monotonic() > end:
                    break
                item = pending.pop()
                if item.IsOffscreen or item.IsPassword:
                    continue
                element = _element(item, len(view.elements))
                if element.label and not element.focused and element.role != "other":
                    view.elements.append(element)
                pending.extend(reversed(item.GetChildren()[:200]))
        except Exception:
            pass  # keep the partial view
        return view if hwnd == ui.GetForegroundWindow() else Snapshot("", secure_input=True)

    def menu(self):
        return [e for e in self.snapshot().elements if e.role == "menu item"]

    def refresh(self, element):
        try:
            control = element.handle
            if control.GetTopLevelControl().NativeWindowHandle != ui.GetForegroundWindow() or control.IsOffscreen:
                return None
            now = _element(control, element.id)
            if now.enabled and not now.secure and (now.role, now.label) == (element.role, element.label):
                return now
        except Exception:
            return None
        return None

    def screenshot(self, max_width=1280):
        raise ActionFailed("Screen capture is unavailable on Windows")

    def perform(self, step: Step, element: Element | None):
        try:
            self._act(step, element)
        except ActionFailed:
            raise
        except Exception as exc:
            raise ActionFailed(f"Windows could not perform {step.kind}: {exc}") from exc

    def _act(self, step, element):
        if self.interrupted():
            raise ActionFailed("Stopped")
        if step.kind == "open":
            before = ui.GetForegroundWindow()
            if package := _package(step.text):
                subprocess.Popen([str(SYSTEM / "explorer.exe"), rf"shell:AppsFolder\{package}!App"])
            else:
                path = APPS.get(step.text)
                if not path or not path.is_file():
                    raise ActionFailed(f"Unsupported Windows app: {step.text}")
                subprocess.Popen([str(path)])
            # A packaged app can appear behind its caller. Try only a unique
            # matching window, and leave focus alone if the user switched.
            for _ in range(5):
                time.sleep(0.15)
                if self.interrupted() or ui.GetForegroundWindow() != before:
                    break
                matches = []
                for window in ui.GetRootControl().GetChildren():
                    try:
                        if _owner(window)[1].lower() == step.text.lower():
                            matches.append(window)
                    except (OSError, psutil.Error):
                        continue
                if len(matches) == 1 and ui.GetForegroundWindow() == before and not self.interrupted():
                    if not matches[0].SetActive() and ui.GetForegroundWindow() == before and not self.interrupted():
                        matches[0].SetFocus()
                    break
            return
        if step.kind == "url":
            url = urlsplit(step.text)
            if url.scheme not in {"http", "https"} or not url.hostname or not step.text.lower().startswith(("http://", "https://")):
                raise ActionFailed("Only web addresses are supported")
            os.startfile(step.text)  # noqa: S606 - validated HTTP(S) URL
            return
        if step.kind == "wait":
            end = time.monotonic() + step.seconds
            while time.monotonic() < end and not self.interrupted():
                time.sleep(0.03)
            return
        hwnd = ui.GetForegroundWindow()
        view = self.glance()
        if not hwnd or view.secure_input or not view.focused or hwnd != ui.GetForegroundWindow():
            raise ActionFailed("No accessible, non-password control has focus")
        if step.kind == "click" and element:
            live = self.refresh(element)
            if live and live.pressable and live.handle.GetInvokePattern().Invoke():
                return
        if step.kind == "press":
            return _press(step.keys)
        if step.kind == "type" and view.focused.role == "field":
            target = view.focused.handle.GetRuntimeId()
            if not target or any(ord(c) < 32 for c in step.text):
                raise ActionFailed("Select an editable field and use single-line text")
            for unit in memoryview(step.text.encode("utf-16-le")).cast("H"):
                focus = ui.GetFocusedControl()
                if (self.interrupted() or not focus or focus.IsPassword or focus.GetRuntimeId() != target
                        or hwnd != ui.GetForegroundWindow()):
                    raise ActionFailed("Stopped or focus changed")
                if not ui.SendUnicodeChar(chr(unit)):
                    raise ActionFailed("Windows blocked input")
            return
        raise ActionFailed(f"Unsupported Windows action or target: {step.kind}")


def watch(engine, pause_on_mouse):
    def poll():
        previous, down, cursor = 0.0, False, ui.GetCursorPos()
        while True:
            pressed = bool(ctypes.windll.user32.GetAsyncKeyState(27) & 0x8000)
            pos = ui.GetCursorPos()
            if pressed and not down:
                if time.monotonic() - previous < 0.7:
                    engine.stop()
                previous = time.monotonic()
            if engine.interruptible and pause_on_mouse and pos != cursor:
                engine.stop()
            down, cursor = pressed, pos
            time.sleep(0.025)

    threading.Thread(target=poll, daemon=True).start()

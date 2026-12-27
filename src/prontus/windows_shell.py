"""Windows shell integration for the Qt app."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton

ROOT = Path(__file__).resolve().parents[2]
LOGO = Path(__file__).with_name("windows.ico")
USER = ctypes.windll.user32
PATHS = {
    "mic": "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0Z M5 10v2a7 7 0 0 0 14 0v-2 M12 19v3 M9 22h6",
    "camera": "M3 6h4l2-3h6l2 3h4v14H3Z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
    "video": "M3 6h12v12H3Z M15 10l6-4v12l-6-4",
    "folder": "M2 5h7l3 3h10v12H2Z M2 11h20",
    "send": "M4 12h15 M13 5l7 7-7 7",
    "stop": "M5 5h14v14H5Z",
    "hide": "M5 9l7 7 7-7",
    "check": "M4 12l5 5L20 6",
    "options": "M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7ZM13 15h4v4h-4Z",
    "crop": "M2 7V2h5m10 0h5v5M2 17v5h5m10 0h5v-5M7 7h10v10H7Z",
}


def symbol(key, color="#195951"):
    from PySide6.QtGui import QPainter

    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[key]}" '
           f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    with QPainter(pix) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    return QIcon(pix)


def button(text, key, action, style=""):
    widget = QPushButton(symbol(key, "#ffffff" if style == "primary" else "#195951"), text)
    widget.setObjectName(style)
    widget.setCursor(Qt.PointingHandCursor)
    widget.setAccessibleName(text.strip() or key)
    widget.setToolTip(text.strip() or key.title())
    widget.clicked.connect(lambda: action())
    return widget


def shortcut(startup=False, enable=True):
    import win32com.client

    shell = win32com.client.Dispatch("WScript.Shell")
    where = "Startup" if startup else "Programs"
    path = Path(shell.SpecialFolders(where)) / "Prontus.lnk"
    if not enable:
        path.unlink(missing_ok=True)
        return
    target = shell.CreateShortcut(str(path))
    target.TargetPath = str(Path(sys.executable).with_name("pythonw.exe"))
    target.Arguments = '-X utf8 -m prontus up' + (" --hidden" if startup else "")
    target.WorkingDirectory = str(ROOT)
    target.IconLocation = str(LOGO)
    target.Save()


def hotkey(combo):
    mods = {"alt": 1, "ctrl": 2, "shift": 4, "cmd": 8}
    keys = {"space": 32, ".": 190, "return": 13, "tab": 9, ",": 188, "/": 191}
    held = 0x4000  # MOD_NOREPEAT
    *parts, key = combo.lower().split("+")
    for name in parts:
        held |= mods[name]
    if not held & 3:
        raise ValueError("Use Ctrl or Alt")
    if len(key) == 1 and key.isascii() and key.isalnum():
        return held, ord(key.upper())
    return held, keys[key]


class Shortcuts(QAbstractNativeEventFilter):
    def __init__(self, keys, callback):
        super().__init__()
        self.actions, self.missing = {}, []
        self.callback = callback
        for index, (combo, action) in enumerate(keys.items(), 100):
            try:
                if USER.RegisterHotKey(None, index, *hotkey(combo)):
                    self.actions[index] = action
                    continue
            except (KeyError, ValueError):
                pass
            self.missing.append(combo)

    def nativeEventFilter(self, kind, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == 0x312 and msg.wParam in self.actions:
            action = self.actions[msg.wParam]
            QTimer.singleShot(0, lambda: self.callback(action))
            return True, 0
        return False, 0

    def close(self):
        for index in self.actions:
            USER.UnregisterHotKey(None, index)

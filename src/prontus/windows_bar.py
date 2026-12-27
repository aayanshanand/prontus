"""Windows command palette, tray and explicit one-request microphone sessions."""
from __future__ import annotations

import ctypes
import math
import os
import queue
import threading
import time

import uiautomation as ui
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from prontus import voice
from prontus.backends.windows_desktop import Recorder
from prontus.windows_shell import LOGO, Shortcuts, button, symbol

STYLE = """
QWidget {background:#f4f7f6; color:#132f30; font-family:'Segoe UI'; font-size:14px}
QLabel#brand {font-size:21px; font-weight:700; letter-spacing:-0.5px}
QLabel#muted {color:#496665;font-size:13px}
QLabel#section {font-weight:600; color:#274745}
QPushButton {background:#ffffff; border:1px solid #d4e1de; border-radius:10px;
 padding:10px 13px; font-weight:600; color:#164542}
QPushButton:hover {background:#e0f4ee; border-color:#93d1c3}
QPushButton:pressed {background:#c2ebe1}
QPushButton:focus, QLineEdit:focus {border:2px solid #138d7c}
QPushButton#primary {background:#00695f; color:white; border-color:#00695f}
QPushButton#primary:hover {background:#00584e}
QPushButton#plain {background:transparent;border:none;padding:8px}
QPushButton#plain:hover {background:#e3edeb}
QPushButton#recording {color:#a32525; background:#ffebea; border-color:#efa2a2}
QPushButton:disabled {background:#dfe6e4;color:#627d7a}
QLineEdit {background:white;border:1px solid #c6d8d5; border-radius:10px; padding:12px; font-size:16px}
QCheckBox::indicator {width:16px; height:16px; border:1px solid #88aaa5; background:white; border-radius:5px}
QCheckBox::indicator:checked {background:#007367; border:3px solid #bce5dc; width:12px; height:12px}
QMenu {background:white;padding:5px;border:1px solid #cfddda}
QMenu::item {padding:8px 24px}
QMenu::item:selected {background:#e0f4ee}
"""


class Pulse(QWidget):
    """Draw the waveform from the current state. Respect reduced motion."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(142)
        self.level = 0.0
        self.state = "Ready"
        self.detail = "Type a request or use the microphone"
        motion = ctypes.c_int()
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(motion), 0)
        self.animate = bool(motion.value)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update)
        self.clock.start(65 if self.animate else 1000)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            w, h = self.width(), self.height()
            gradient = QLinearGradient(0, 0, w, h)
            gradient.setColorAt(0, QColor("#053837"))
            gradient.setColorAt(1, QColor("#096962"))
            p.setPen(Qt.NoPen)
            p.setBrush(gradient)
            p.drawRoundedRect(QRectF(0, 0, w, h), 18, 18)
            t = time.monotonic() if self.animate else 0
            active = self.state in {"Listening", "Working", "Loading voice", "Recording"}
            for i in range(31):
                a = (i - 15) / 15
                speed = 6 if active else 1.65
                amplitude = 10 + 36 * self.level if self.state == "Listening" else 42 if active else 27
                length = 3 + amplitude * (1 - a*a) * (0.56 + 0.44 * math.sin(i * 0.77 + speed*t))
                x = w - 219 + i * 6
                p.setPen(QPen(QColor("#ffbb51" if i == 15 else "#84e8d4"), 3.3, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(x, h/2-length), QPointF(x, h/2+length))
            p.setPen(QColor("#ffffff"))
            p.setFont(QFont("Segoe UI", 23, QFont.DemiBold))
            p.drawText(25, 66, self.state)
            p.setPen(QColor("#c3eee6"))
            p.setFont(QFont("Segoe UI", 10))
            p.drawText(26, 98, self.detail)


class Window(QWidget):
    def __init__(self, engine, cfg):
        super().__init__()
        self.engine, self.cfg = engine, cfg
        self.events = queue.Queue()
        self.listener = None
        self.loading = self.busy = self.listening = self.quitting = False
        self.session = 0
        self.rec = engine.backend.recorder = Recorder()
        self.setWindowTitle(cfg.name)
        self.setWindowIcon(QIcon(str(LOGO)))
        self.setMinimumWidth(690)
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(16)

        def row():
            line = QHBoxLayout()
            line.setSpacing(10)
            layout.addLayout(line)
            return line

        header = row()
        logo = QLabel()
        logo.setPixmap(self.windowIcon().pixmap(40, 40))
        header.addWidget(logo)
        header.addWidget(self.label(cfg.name, "brand"))
        header.addStretch()
        header.addWidget(self.label("Offline" if cfg.offline else "Online enabled"))
        header.addWidget(button("", "options", self.preferences, "plain"))
        header.addWidget(button("", "hide", self.dismiss, "plain"))
        self.pulse = Pulse()
        layout.addWidget(self.pulse)
        command = row()
        self.entry = QLineEdit()
        self.entry.setAccessibleName("Request")
        self.entry.setPlaceholderText("Try “open Notepad”")
        self.entry.returnPressed.connect(self.submit)
        command.addWidget(self.entry, 1)
        self.mic = button(" Speak", "mic", self.talk)
        self.go = button(" Run", "send", self.submit, "primary")
        command.addWidget(self.mic)
        command.addWidget(self.go)
        self.review = QCheckBox("Review voice commands before running")
        self.review.setChecked(True)
        self.review.setCursor(Qt.PointingHandCursor)
        self.review.setToolTip("When unchecked, the first spoken request runs after a pause.")
        layout.addWidget(self.review)
        layout.addWidget(self.label("Screen capture", "section"))
        controls = row()
        self.shot = button(" Screenshot", "camera", lambda: self.execute("take a screenshot"))
        self.area = button(" Select area", "crop", lambda: self.execute("screenshot of an area"))
        self.record = button(" Record", "video", self.toggle_record)
        for widget in (self.shot, self.area, self.record, button(" Captures", "folder", self.captures)):
            controls.addWidget(widget, 1)
        self.status = self.label("Ctrl + Alt + M   Speak     ·     Ctrl + Alt + Space   Show or hide     ·     Esc twice   Stop")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(36)
        layout.addWidget(self.status)
        self.menu = QMenu(self)
        self.menu.addAction(self.windowIcon(), "Show Prontus", self.reveal)
        self.menu.addAction(symbol("mic"), "Speak", self.talk)
        self.menu.addAction(symbol("camera"), "Screenshot", lambda: self.execute("take a screenshot"))
        self.menu.addAction(symbol("folder"), "Open captures", self.captures)
        self.menu.addAction(symbol("stop"), "Stop", self.stop)
        self.menu.addAction(symbol("check"), "Pending reminders", self.reminders)
        self.menu.addAction(symbol("options"), "Start at login…", self.autostart)
        self.menu.addSeparator()
        self.menu.addAction("Quit Prontus", self.quit)
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip(cfg.name)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.activate_tray)
        self.tray.show()
        self.hotkeys = Shortcuts(cfg.keys, self.dispatch)
        QApplication.instance().installNativeEventFilter(self.hotkeys)
        if self.hotkeys.missing:
            self.status.setText("Unavailable shortcuts  " + ", ".join(self.hotkeys.missing))
        self.alarm = QTimer(self)
        self.alarm.timeout.connect(self.notifications)
        self.alarm.start(5000)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(60)
        self.entry.setFocus()

    @staticmethod
    def label(text, style="muted"):
        label = QLabel(text)
        label.setObjectName(style)
        label.setTextFormat(Qt.PlainText)
        return label

    def state(self, name="Ready", detail="Type a request or use the microphone"):
        if name == "Ready" and self.rec.active:
            name, detail = "Recording", "All displays • No audio • Stop to save"
        self.pulse.state, self.pulse.detail = name, detail
        self.pulse.setAccessibleName(f"{name}. {detail}")
        self.pulse.update()
        self.tray.setToolTip(f"{self.cfg.name} · {name}" + (" · Recording" if self.rec.active else ""))
        self.mic.setText(" Cancel" if self.listening else " Speak")
        self.mic.setIcon(symbol("stop" if self.listening else "mic"))
        self.mic.setEnabled(not self.busy and not self.loading)
        for widget in (self.entry, self.go, self.shot, self.area, self.record):
            widget.setEnabled(not self.busy and not self.listening and not self.loading)

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.entry.setFocus()

    def dismiss(self):
        if self.listening or self.loading:
            self.session += 1
            self.silence()
            self.state()
        if self.tray.isSystemTrayAvailable():
            self.hide()
        else:
            self.showMinimized()

    def activate_tray(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.reveal()

    def preferences(self):
        self.menu.popup(self.mapToGlobal(self.rect().topRight()))

    def autostart(self):
        from prontus.windows_shell import shortcut

        result = QMessageBox.question(self, self.cfg.name, "Start in the tray when you sign in to Windows?",
                                      QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Cancel)
        if result != QMessageBox.Cancel:
            shortcut(startup=True, enable=result == QMessageBox.Yes)
            self.status.setText("Start at login enabled" if result == QMessageBox.Yes else "Start at login disabled")

    def notifications(self):
        import sqlite3

        if self.engine.backend.locked():
            return
        try:
            items = self.engine.backend.diary.due()
        except (OSError, sqlite3.Error):
            self.status.setText("Could not check your reminders. Retrying shortly.")
            return
        if items:
            self.tray.showMessage(self.cfg.name, "\n".join(items))
            self.status.setText(" • ".join(items))

    def reminders(self):
        items = self.engine.backend.diary.pending()
        QMessageBox.information(self, "Pending reminders", "\n".join(items) or "No pending reminders")

    def captures(self):
        path = self.cfg.home / "captures"
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(path)  # noqa: S606

    def dispatch(self, action):
        if action == "show":
            self.dismiss() if self.isVisible() else self.reveal()
        elif action == "stop":
            self.stop()
        elif action == "talk":
            self.talk()
        else:
            self.execute(action)

    def stop(self):
        self.session += 1
        self.engine.stop()
        self.silence()
        if self.rec.active:
            self.finish_record()
        if not self.busy:
            self.state()

    def silence(self):
        self.listening = False
        if self.listener and self.listener.listening:
            self.listener.stop()

    def talk(self):
        if self.busy or self.loading:
            return
        if self.listening:
            self.session += 1
            self.silence()
            self.state()
            return
        self.reveal()
        if not self.listener:
            self.loading = True
            self.state("Loading voice", "Preparing the offline speech model")
            threading.Thread(target=self.load_voice, args=(self.session,), daemon=True).start()
            return
        self.session += 1
        self.listening = True
        self.listener.start(self.session)
        self.state("Listening", "Say one request, then pause")
        self.status.setText("Microphone on. Press Cancel to discard this request.")
        token = self.session
        QTimer.singleShot(120000, lambda: self.timeout(token))

    def timeout(self, token):
        if token == self.session and self.listening:
            self.silence()
            self.state()
            self.status.setText("Speech request timed out.")

    def load_voice(self, token):
        try:
            if not voice.installed(self.cfg.home, self.cfg.language):
                raise ValueError("Run install.cmd to download the offline speech model.")
            from prontus.windows_voice import Dictation

            listener = Dictation(self.cfg, self.engine.backend.apps(), self.events)
            self.events.put(("loaded", listener, token))
        except Exception as exc:
            self.events.put(("error", str(exc), token))

    def tick(self):
        if self.record.objectName() == "recording" and not self.rec.active:
            self.finish_record()
        while not self.events.empty():
            kind, value, token = self.events.get_nowait()
            if kind == "done":
                self.complete(value)
            elif kind == "loaded":
                self.loading = False
                self.listener = value
                if token == self.session:
                    self.talk()
                else:
                    self.state()
            elif token != self.session:
                if kind == "error" and self.loading:
                    self.loading = False
                    self.state()
                continue
            elif kind == "error":
                self.loading = False
                self.silence()
                self.state("Voice unavailable", "Check microphone access in Windows Settings")
                self.status.setText(value)
            elif self.listening and token == self.session:
                if kind == "level":
                    self.pulse.level = value
                    continue
                if kind == "decoding":
                    self.state("Transcribing", "Microphone off • Processing on this PC")
                    continue
                if value:
                    self.status.setText(value)
                if kind == "heard":
                    self.silence()
                    self.state()
                    self.entry.setText(value)
                    if self.review.isChecked():
                        self.status.setText("Check the transcript, then press Enter to run.")
                        self.entry.setFocus()
                    else:
                        self.submit()

    def submit(self):
        self.execute(self.entry.text().strip())

    def execute(self, request):
        if not request or self.busy or self.loading or self.listening:
            return
        self.busy = True
        self.engine.backend.saved = None
        self.state("Working", "Press Esc twice to stop")
        self.hide()
        token = self.session

        def start():
            if token != self.session:
                self.complete((False, "Cancelled", request))
            else:
                threading.Thread(target=self.worker, args=(request,), daemon=True).start()

        QTimer.singleShot(250, start)

    def worker(self, request):
        try:
            with ui.UIAutomationInitializerInThread():
                result = self.engine.run(request)
            message = result.message or ("Done" if result.ok else "Stopped")
            outcome = (result.ok, message, request)
        except Exception as exc:
            outcome = (False, str(exc), request)
        self.events.put(("done", outcome, 0))

    def complete(self, outcome):
        self.busy = False
        ok, message, request = outcome
        if ok and request == self.entry.text().strip():
            self.entry.clear()
        if self.engine.backend.saved:
            message = f"Saved  {self.engine.backend.saved}"
        self.status.setText(message)
        self.record_ui()
        self.state()
        if request != "screenshot of an area" or not ok:
            self.reveal()

    def toggle_record(self):
        if self.rec.active:
            self.finish_record()
        else:
            self.execute("start screen recording")

    def record_ui(self):
        active = self.rec.active
        self.record.setObjectName("recording" if active else "")
        self.record.setText(" Stop recording" if active else " Record")
        self.record.setIcon(symbol("stop" if active else "video"))
        self.record.style().unpolish(self.record)
        self.record.style().polish(self.record)
        self.tray.setIcon(symbol("stop", "#ed4646") if active else self.windowIcon())
        self.setWindowTitle(self.cfg.name + (" • Recording" if active else ""))

    def finish_record(self):
        try:
            path = self.rec.stop()
            self.status.setText(f"Saved  {path}" if path else "No recording active")
        except Exception as exc:
            self.status.setText(str(exc))
        self.record_ui()
        self.state()

    def closeEvent(self, event):
        if not self.quitting and self.tray.isSystemTrayAvailable():
            self.session += 1
            self.silence()
            self.state()
            self.hide()
            event.ignore()
        else:
            event.accept()
            self.quit()

    def quit(self):
        if self.quitting:
            return
        self.quitting = True
        self.stop()
        self.hotkeys.close()
        self.tray.hide()
        QApplication.instance().quit()


def run(engine, cfg, hidden=False):
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Prontus.Desktop")
    from prontus import windows_control

    app = QApplication([])
    if windows_control.send(cfg, {"do": "show"}) is not None:
        return 0
    app.setQuitOnLastWindowClosed(False)
    window = Window(engine, cfg)
    server = windows_control.serve(window)
    app.aboutToQuit.connect(window.quit)
    if not hidden or not window.tray.isSystemTrayAvailable():
        window.reveal()
    code = app.exec()
    server.close()
    if engine.planner:
        engine.planner.close()
    return code

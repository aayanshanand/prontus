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

from prontus import voice, whose
from prontus.backends.windows_desktop import Recorder
from prontus.windows_assistant import Assistant
from prontus.windows_shell import LOGO, Shortcuts, button, symbol

STYLE = """
QWidget {background:#181c1d; color:#edf3f2; font-family:'Segoe UI'; font-size:14px}
QLabel#brand {font-size:21px; font-weight:700; letter-spacing:-0.5px}
QLabel#muted {color:#a3b1af;font-size:13px}
QLabel#section {font-weight:600; color:#dce8e6}
QPushButton {background:#262d2d; border:1px solid #3a4443; border-radius:10px;
 padding:10px 13px; font-weight:600; color:#ebf2ef}
QPushButton:hover {background:#324b48; border-color:#529386}
QPushButton:pressed {background:#194340}
QPushButton:focus, QLineEdit:focus {border:2px solid #3fd9bf}
QPushButton#primary {background:#3fd9bf; color:#03231f; border-color:#3fd9bf}
QPushButton#primary:hover {background:#6de4cf}
QPushButton#plain {background:transparent;border:none;padding:8px}
QPushButton#plain:hover {background:#313837}
QPushButton#recording {color:#a32525; background:#ffebea; border-color:#efa2a2}
QPushButton:disabled {background:#222928;color:#869391}
QLineEdit {background:#272c2c;border:1px solid #404948; border-radius:10px; padding:12px; font-size:16px}
QCheckBox::indicator {width:16px; height:16px; border:1px solid #88aaa5; background:#272c2c; border-radius:5px}
QCheckBox::indicator:checked {background:#007367; border:3px solid #bce5dc; width:12px; height:12px}
QPlainTextEdit {background:#272c2c; border:1px solid #404948; border-radius:11px; padding:10px; font-size:15px}
QLineEdit#find {padding:6px; font-size:13px; border-radius:8px}
QComboBox {padding:9px 15px; background:#272c2c; border:1px solid #46504e; border-radius:10px; font-weight:600}
QMenu {background:#272c2c;padding:5px;border:1px solid #cfddda}
QMenu::item {padding:8px 24px}
QMenu::item:selected {background:#324b48}
"""


class Pulse(QWidget):
    """Draw the waveform from the current state. Respect reduced motion."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(122)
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
            p.drawText(25, 55, self.state)
            p.setPen(QColor("#c3eee6"))
            p.setFont(QFont("Segoe UI", 10))
            p.drawText(26, 87, self.detail)


class Window(Assistant, QWidget):
    def __init__(self, engine, cfg):
        super().__init__()
        self.engine, self.cfg = engine, cfg
        self.events = queue.Queue()
        self.listener = None
        self.preparing = False
        self.loading = self.busy = self.listening = self.quitting = False
        self.session = 0
        self.rec = engine.backend.recorder = Recorder()
        self.setWindowTitle(cfg.name)
        self.setWindowIcon(QIcon(str(LOGO)))
        self.setMinimumWidth(740)
        self.resize(780, 740)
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
        self.connection = self.label("")
        header.addWidget(self.connection)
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
        self.tools(layout, row)
        self.destination()
        layout.addWidget(self.label("Screen capture", "section"))
        controls = row()
        self.shot = button(" Screenshot", "camera", lambda: self.execute("take a screenshot"))
        self.area = button(" Select area", "crop", lambda: self.execute("screenshot of an area"))
        self.record = button(" Record", "video", self.toggle_record)
        for widget in (self.shot, self.area, self.record, button(" Draw", "pen", self.draw),
                       button(" Captures", "folder", self.captures)):
            controls.addWidget(widget, 1)
        self.status = self.label("Ctrl + Alt + M   Speak     ·     Ctrl + Alt + Space   Show or hide     ·     Esc twice   Stop")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(36)
        layout.addWidget(self.status)
        from prontus.windows_dashboard import Dashboard, at_login
        from prontus.windows_palette import Palette

        self.dashboard = Dashboard(self)
        self.floating = Palette(self)
        self.owner.on = cfg.own_voice
        # Stop stays latched until the next command. Idle OCR and new Live sessions
        # must still be able to take a foreground capture after cancellation.
        interrupted = engine.backend.interrupted
        engine.backend.interrupted = lambda: engine.running and interrupted()
        self.engine.confirm = self.floating.approve
        self.engine.on_target = lambda step, rect: self.events.put(("target", (step, rect), self.session))
        self.engine.withdraw = lambda: self.events.put(("withdraw", None, self.session))
        self.engine.backend.pause_on_mouse = cfg.pause_on_mouse
        self.return_panel = False
        from prontus.windows_ink import Ink

        self.ink = Ink()
        engine.backend.annotate = lambda step: self.events.put(("ink", step, self.session))
        self.menu = QMenu(self)
        self.menu.setAttribute(Qt.WA_TranslucentBackground)
        self.menu.setWindowFlags(self.menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.menu.setStyleSheet("""
            QMenu {background:#22262b;color:#f1f3f5;border:1px solid #4d545d;border-radius:10px;
                   padding:5px;font:14px "Segoe UI"}
            QMenu::item {padding:6px 18px 6px 8px;border-radius:6px;margin:1px 0}
            QMenu::item:selected {background:#2a64c5;color:#ffffff}
            QMenu::icon {padding-left:6px}
            QMenu::indicator {width:0px;height:0px}
            QMenu::indicator:checked {image:none}
        """)
        self.menu.addAction("Open Prontus…", self.dashboard.open_home)
        self.menu.addAction("Show or hide the bar", self.floating.toggle)
        self.menu.addAction("Microphone on or off", self.talk)
        self.menu.addAction("Share my screen and talk", self.sharing)
        self.menu.addAction("Small icon", lambda: self.set_option("tray", "mini"))
        self.menu.addAction("Wide bar", lambda: self.set_option("tray", "wide"))
        speech = self.menu.addAction("Speak replies")
        login = self.menu.addAction("Start at login")
        speech.setCheckable(True)
        login.setCheckable(True)
        def sync_checks():
            speech.setChecked(self.cfg.speak)
            login.setChecked(at_login())
            for act in (speech, login):
                act.setIcon(symbol("check", "#f1f3f5") if act.isChecked() else QIcon())
                act.setIconVisibleInMenu(True)
        self.menu.aboutToShow.connect(sync_checks)
        speech.triggered.connect(lambda on: self.set_option("speak", on))
        login.triggered.connect(lambda on: self.set_option("login", on))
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
        if voice.installed(cfg.home, cfg.language):
            QTimer.singleShot(1500, self.warm_voice)

    def warm_voice(self):
        if self.listener or self.preparing or self.quitting:
            return
        self.preparing = True
        threading.Thread(target=self.load_voice, args=(self.cfg,), daemon=True, name="voice-warm").start()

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
        if hasattr(self, "dashboard"):
            self.dashboard.tell({"mood": "thinking" if self.busy else "listening" if self.listening else "idle"})
        self.tray.setToolTip(f"{self.cfg.name} · {name}" + (" · Recording" if self.rec.active else ""))
        self.mic.setText(" Cancel" if self.listening else " Speak")
        self.mic.setIcon(symbol("stop" if self.listening else "mic"))
        self.mic.setEnabled(not self.busy and not self.loading)
        for widget in (self.entry, self.go, self.shot, self.area, self.record):
            widget.setEnabled(not self.busy and not self.listening and not self.loading)

    def reveal(self):
        self.return_panel = False
        self.floating.hide()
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
            self.dashboard.open_home()

    def preferences(self):
        self.menu.popup(self.mapToGlobal(self.rect().topRight()))

    def set_option(self, name, value):
        result = self.dashboard.desk.call("set", {"name": name, "value": value})
        if "error" in result:
            QMessageBox.warning(self, self.cfg.name, result["error"])
        elif name == "tray":
            self.floating.mode(value != "wide")

    def apply(self, cfg):
        from prontus.config import PACE

        old, self.cfg = self.cfg, cfg
        self.engine.terminal, self.engine.confirm_all = cfg.terminal, cfg.confirm_all
        self.engine.pace, self.engine.few = PACE[cfg.pace], cfg.few_questions
        self.engine.history.on = cfg.history
        self.engine.backend.pause_on_mouse = cfg.pause_on_mouse
        self.owner.on = cfg.own_voice
        if old.name != cfg.name:
            self.engine.rename(cfg.name)
            self.dashboard.setWindowTitle(cfg.name)
            self.setWindowTitle(cfg.name)
        if old.keys != cfg.keys:
            app = QApplication.instance()
            app.removeNativeEventFilter(self.hotkeys)
            self.hotkeys.close()
            self.hotkeys = Shortcuts(cfg.keys, self.dispatch)
            app.installNativeEventFilter(self.hotkeys)
        if old.tray != cfg.tray:
            self.floating.mode(cfg.tray != "wide", False)
        if old.speak != cfg.speak:
            self.floating.speech.set()
            self.live_audio()
        self.destination()

    def forget_voice(self):
        self.silence()
        self.session += 1
        self.listener = None

    def ask_from_window(self, text):
        if self.listening or self.loading or self.busy:
            return
        self.dashboard.hide()
        self.hide()
        self.floating.mode(False)
        if not self.live:
            self.source.setCurrentIndex(0)
        self.entry.setText(text)
        self.submit()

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
            self.floating.toggle()
        elif action == "stop":
            self.stop()
        elif action == "talk":
            self.talk()
        else:
            self.execute(action)

    def stop(self):
        self.floating.speech.set()
        self.floating.target.hide()
        self.ink.dismiss()
        if self.floating.pending:
            self.floating.pending.reject()
        if self.enrolling:
            self.owner.lessons = None
            self.enrolling = False
            self.source.setEnabled(True)
            self.floating.card.hide()
            self.floating.lesson_card.hide()
        if self.live:
            self.end_live()
        self.session += 1
        self.engine.stop()
        self.silence()
        if self.rec.active:
            self.finish_record()
        self.floating.mark.stopped = time.monotonic() + 0.9
        self.floating.mark.update()
        if not self.busy:
            self.state()

    def silence(self):
        self.loading = self.listening = False
        if self.listener and self.listener.listening:
            self.listener.stop()

    def talk(self):
        if self.busy or self.loading:
            return
        if self.listening:
            self.hands_free = self.listen_next = False
            self.session += 1
            self.silence()
            self.state()
            return
        self.floating.speech.set()
        if not self.isVisible():
            self.floating.mode(False, not self.hands_free)
        if not self.listener:
            self.loading = True
            self.state("Loading voice", "Preparing the offline speech model")
            self.want_voice = self.session
            self.warm_voice()
            return
        self.session += 1
        self.listening = True
        self.listener.start(self.session)
        self.state("Opening microphone", "Wait for Listening before speaking")
        self.status.setText("Preparing microphone…")
        token = self.session
        QTimer.singleShot(120000, lambda: self.timeout(token))

    def timeout(self, token):
        if token == self.session and self.listening:
            self.silence()
            self.state()
            self.status.setText("Speech request timed out.")

    def load_voice(self, cfg):
        try:
            if not voice.installed(cfg.home, cfg.language):
                raise ValueError("Run install.cmd to download the offline speech model.")
            from prontus.windows_voice import Dictation

            with ui.UIAutomationInitializerInThread():
                names = self.engine.backend.apps()
            listener = Dictation(cfg, names, self.events, self.owner)
            self.events.put(("prepared", listener, cfg.language))
        except Exception as exc:
            self.events.put(("prepared", str(exc), cfg.language))

    def tick(self):
        if self.record.objectName() == "recording" and not self.rec.active:
            self.finish_record()
        self.floating.sync()
        while not self.events.empty():
            kind, value, token = self.events.get_nowait()
            if kind == "ink" and token == self.session:
                self.ink.mark(value)
            elif kind == "target" and token == self.session and value[0].kind != "draw":
                self.floating.highlight(*value)
            elif kind == "withdraw":
                if self.floating.pending:
                    self.floating.pending.reject()
            elif kind == "approval":
                if token == self.session and self.busy:
                    self.floating.ask(*value)
                else:
                    value[2].set()
            elif kind == "speech_error":
                self.status.setText("Speech output unavailable. Check Windows audio settings.")
            elif kind == "live":
                if token == self.live_id:
                    self.live_update(*value)
            elif kind == "lesson":
                if self.enrolling and token == self.session:
                    self.lesson(value)
            elif kind == "answer":
                self.busy = False
                self.source.setEnabled(True)
                self.state()
                if token == self.session:
                    ok, text, request, fallback = value
                    self.respond(self.source.currentText(), text)
                    if fallback and self.entry.text() == request:
                        self.fallback.show()
                        if not self.isVisible():
                            self.reveal()
                    if ok:
                        self.floating.speak(text)
                    if ok and self.entry.text() == request:
                        self.entry.clear()
                else:
                    self.respond("Cancelled", "Response discarded.")
            elif kind == "done":
                self.complete(value)
            elif kind == "prepared":
                self.preparing = False
                if self.quitting:
                    continue
                if token != self.cfg.language:
                    self.warm_voice()
                    continue
                requested = self.loading and self.want_voice == self.session
                self.loading = False
                if not isinstance(value, str):
                    self.listener = value
                    if requested:
                        self.talk()
                elif requested:
                    self.state("Voice unavailable", "Check the offline speech model")
                    self.status.setText(value)
            elif token != self.session:
                continue
            elif kind == "error":
                self.hands_free = self.listen_next = False
                self.loading = False
                self.silence()
                if value.startswith(("No words recognized", "No speech detected")):
                    self.state("Try again", "Wait for Listening, then say a complete phrase")
                elif value.startswith("Voice not recognized"):
                    self.state("Voice not matched", "Try again or type the request")
                else:
                    self.state("Voice unavailable", "Check the microphone and offline speech model")
                self.status.setText(value)
            elif self.listening and token == self.session:
                if kind == "ready":
                    self.state("Listening", "Say one request, then pause")
                    self.status.setText("Microphone on. Press Cancel to discard this request.")
                    continue
                if kind == "level":
                    self.pulse.level = value
                    continue
                if kind == "decoding":
                    self.state("Transcribing", "Microphone off • Processing on this PC")
                    continue
                if kind == "partial":
                    self.status.setText(value)
                    self.floating.hint.setText(value)
                    continue
                if value:
                    self.status.setText(value)
                if kind == "heard":
                    self.silence()
                    self.state()
                    self.entry.setText(value)
                    if self.live and self.hands_free:
                        if self.live.view:
                            self.submit()
                        else:
                            self.hands_free = self.listen_next = False
                            self.status.setText("Sharing paused. Review your transcript before sending.")
                    elif self.review.isChecked() or self.source.currentIndex() != 0:
                        self.status.setText("Check the transcript, then press Enter to run.")
                        self.entry.setFocus()
                    else:
                        self.submit()

    def draw(self):
        if self.busy or self.enrolling or self.listening or self.loading:
            return
        self.dashboard.hide()
        self.hide()
        self.floating.mode(True, False)
        self.ink.begin()

    def submit(self):
        request = self.entry.text().strip()
        if not request or self.listening or self.busy or self.loading:
            return
        if self.enrolling:
            self.lesson("Enrollment is in progress.")
            return
        if self.source.currentIndex() and not self.live:
            self.ask_cloud(request)
            return
        if request.lower() in {"draw on screen", "draw on my screen", "freehand drawing", "start drawing", "annotate screen"}:
            self.entry.clear()
            self.draw()
        elif request.lower() in {"share full screen", "share my entire screen", "share all displays"} and not self.live:
            self.entry.clear()
            self.sharing(desktop=True)
        elif request.lower() in {"share my screen", "share my screen and talk"} and not self.live:
            self.entry.clear()
            self.sharing()
        elif self.live and request.lower() in {"stop sharing", "stop screen sharing"}:
            self.end_live()
        elif self.source.currentIndex():
            self.ask_cloud(request)
        elif (whose.LEARN.fullmatch(request) and not self.owner.has_profile
              or whose.FORGET.fullmatch(request) and self.owner.has_profile):
            self.voice_id()
        elif self.reader and request.lower() in {"what did i miss", "recent text", "what happened earlier"}:
            self.recent()
        else:
            self.execute(request)

    def execute(self, request):
        if not request or self.busy or self.loading or self.listening or self.enrolling:
            return
        self.busy = True
        self.return_panel = self.isVisible()
        self.floating.hide()
        self.dashboard.hide()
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
        if not self.return_panel:
            self.floating.mode(self.cfg.tray == "mini", False)
        if self.return_panel and (request != "screenshot of an area" or not ok):
            self.reveal()
        self.respond("Prontus" if ok else "Could not complete request", message, request)
        self.dashboard.tell({"finished": True, "mood": "done" if ok else "stopped"})
        if ok:
            self.floating.mark.result = time.monotonic() + 1.3
            self.floating.speak(message)
        else:
            self.floating.mark.stopped = time.monotonic() + 0.9
        self.floating.say_caption(message, request)
        self.status.setText("Ready" if ok else "Check the reply above.")
        self.record_ui()
        self.state()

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
        if self.reader:
            self.reader.stop()
        self.stop()
        self.hotkeys.close()
        self.floating.hide()
        self.floating.badge.hide()
        self.dashboard.hide()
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
        window.dashboard.open_home()
        window.floating.mode(cfg.tray != "wide", False)
    code = app.exec()
    server.close()
    if engine.planner:
        engine.planner.close()
    return code

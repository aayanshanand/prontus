"""The floating Prontus command bar, reply card and session indicator."""
from __future__ import annotations

import math
import threading
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from prontus import shapes
from prontus.windows_shell import symbol

FLAGS = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
STYLE = """
QWidget{font:14px "Segoe UI";color:#eff7f5;background:transparent}
QFrame#surface{background:rgba(22,30,30,246);border:1px solid #4b5756;border-radius:21px}
QLineEdit{font-size:17px;border:none;selection-background-color:#196b61}
QPlainTextEdit{border:none;font-size:15px;selection-background-color:#196b61}
QLabel#hint{font-size:12px;color:#adbfbc}
QPushButton{border:0;border-radius:14px;padding:6px}
QPushButton:hover,QPushButton:focus{background:#384443}
QPushButton#go{background:#3ed9bd;color:#072720;padding:7px 14px}
QPushButton#go:hover{background:#76efdb}
"""


def control(key, name, fn):
    b = QPushButton(symbol(key, "#d0e2de"), "")
    b.setToolTip(name)
    b.setAccessibleName(name)
    b.setFixedSize(34, 34)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(fn)
    return b


def surface(widget):
    widget.setAttribute(Qt.WA_TranslucentBackground)
    widget.setStyleSheet(STYLE)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    box = QFrame()
    box.setObjectName("surface")
    layout.addWidget(box)
    return box


class Mark(QWidget):
    def __init__(self, palette):
        super().__init__()
        self.palette = palette
        self.setFixedSize(48, 48)
        self.setToolTip("Open Prontus • Drag to move")
        self.setCursor(Qt.PointingHandCursor)
        self.points = shapes.SHAPES["arrow"]
        self.dot = shapes.DOTS["arrow"]
        self.result = 0
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update)

    def showEvent(self, event):
        self.clock.start(40 if self.palette.host.pulse.animate else 300)

    def hideEvent(self, event):
        self.clock.stop()

    def mousePressEvent(self, event):
        self.start = event.globalPosition().toPoint()
        self.origin = self.palette.pos()

    def mouseMoveEvent(self, event):
        delta = event.globalPosition().toPoint() - self.start
        if delta.manhattanLength() >= QApplication.startDragDistance():
            self.palette.move(self.origin + delta)
            self.palette.anchor()

    def mouseReleaseEvent(self, event):
        if (event.globalPosition().toPoint() - self.start).manhattanLength() < QApplication.startDragDistance():
            if self.palette.mini:
                self.palette.mode(False)
            else:
                self.palette.host.dashboard.open_home()

    def paintEvent(self, event):
        h = self.palette.host
        now = time.monotonic()
        key = "needle" if h.busy or h.loading else "tick" if now < self.result else "arrow"
        animate = h.pulse.animate

        def mix(a, b):
            return tuple(x + (y - x) * (.26 if animate else 1) for x, y in zip(a, b, strict=True))

        self.points = [mix(p, q) for p, q in zip(self.points, shapes.SHAPES[key], strict=True)]
        self.dot = mix(self.dot, shapes.DOTS[key])
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.translate(24, 24)
            if animate and key == "needle":
                painter.rotate(110 * now)
            painter.translate(-24, -24)
            pts = [QPointF(x, 48-y) for x, y in self.points]
            for side, color in ((pts[:5], shapes.DEEP), (pts[4:] + pts[:1], shapes.LIGHT)):
                tint = QColor.fromRgbF(*color)
                painter.setBrush(tint)
                pen = QPen(tint, shapes.ROUND)
                pen.setJoinStyle(Qt.RoundJoin)
                painter.setPen(pen)
                painter.drawPolygon(QPolygonF(side))
            x, y, r = self.dot
            if animate and h.listening:
                r += 1.5 * math.sin(now * 8) + 3 * h.pulse.level
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor.fromRgbF(*shapes.WARM))
            painter.drawEllipse(QPointF(x, 48-y), r, r)


class Palette(QWidget):
    def __init__(self, host):
        super().__init__(None, FLAGS)
        self.host = host
        self.mini = False
        self.setWindowTitle("Prontus bar")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.box = surface(self)
        self.row = QHBoxLayout(self.box)
        self.mark = Mark(self)
        self.row.addWidget(self.mark)
        self.fields = QWidget()
        fields = QVBoxLayout(self.fields)
        fields.setContentsMargins(3, 0, 3, 0)
        fields.setSpacing(2)
        self.input = QLineEdit()
        self.input.setMaxLength(4000)
        self.input.setAccessibleName("Request")
        self.input.textEdited.connect(host.entry.setText)
        host.entry.textChanged.connect(self.input.setText)
        self.input.returnPressed.connect(host.submit)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setTextFormat(Qt.PlainText)
        fields.addWidget(self.input)
        fields.addWidget(self.hint)
        self.row.addWidget(self.fields, 1)
        self.mic = control("mic", "Speak or cancel", host.talk)
        self.stop = control("stop", "Stop", host.stop)
        self.fold = control("hide", "Small icon", lambda: self.mode(True))
        for b in (self.mic, self.stop, self.fold):
            self.row.addWidget(b)
        self.card = QWidget(None, FLAGS)
        self.card.setAttribute(Qt.WA_ShowWithoutActivating)
        col = QVBoxLayout(surface(self.card))
        col.setContentsMargins(17, 8, 13, 14)
        head = QHBoxLayout()
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setStyleSheet("color:#48dfbf;font-weight:600")
        head.addWidget(self.title, 1)
        self.up = control("up", "Mark right", lambda: self.rate(True))
        self.down = control("down", "Mark wrong", lambda: self.rate(False))
        for b in (self.up, self.down, control("copy", "Copy reply", self.copy), control("close", "Dismiss", self.card.hide)):
            head.addWidget(b)
        col.addLayout(head)
        self.reply = QPlainTextEdit()
        self.reply.setReadOnly(True)
        col.addWidget(self.reply)
        self.badge = QWidget(None, FLAGS | Qt.WindowDoesNotAcceptFocus)
        badge = QHBoxLayout(surface(self.badge))
        badge.setContentsMargins(16, 4, 8, 4)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.PlainText)
        badge.addWidget(self.notice)
        end = QPushButton("Stop")
        end.clicked.connect(self.stop_capture)
        badge.addWidget(end)
        self.saved = {}
        self.said = ""
        self.target = QWidget(None, FLAGS | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.target.setAttribute(Qt.WA_TranslucentBackground)
        self.target.setAttribute(Qt.WA_ShowWithoutActivating)
        self.ring = QFrame(self.target)
        self.ring.setStyleSheet("border:3px solid #39dbbc;border-radius:7px;background:rgba(30,200,170,25)")
        self.caption = QLabel(self.target)
        self.caption.setTextFormat(Qt.PlainText)
        self.caption.setStyleSheet("background:#123d37;color:#eafff9;padding:6px;border-radius:5px")
        self.fade = QTimer(self.target)
        self.fade.setSingleShot(True)
        self.fade.timeout.connect(self.target.hide)
        self.pending = None
        self.speech = threading.Event()
        self.sync()

    def highlight(self, step, rect):
        self.target.hide()
        if not rect or rect.w <= 0 or rect.h <= 0 or step.kind == "type":
            return
        # UI Automation gives physical pixels. Qt positions overlays in logical pixels.
        for screen in QApplication.screens():
            area, scale = screen.geometry(), screen.devicePixelRatio()
            x = round((rect.x - area.x()) / scale)
            y = round((rect.y - area.y()) / scale)
            if not (0 <= x < area.width() and 0 <= y < area.height()):
                continue
            w, h = max(18, round(rect.w / scale)), max(18, round(rect.h / scale))
            above = y > 40
            self.caption.setText((step.label or step.kind.replace("_", " ").title())[:65])
            self.caption.adjustSize()
            self.ring.setGeometry(0, 36 if above else 0, w + 8, h + 8)
            self.caption.move(0, 0 if above else h + 12)
            self.target.setGeometry(area.x()+x-4, area.y()+y-(40 if above else 4),
                                    max(w+8, self.caption.width()), h+46)
            self.target.show()
            self.fade.start(3500 if step.kind == "point" else 600)
            break

    def stop_capture(self):
        self.host.stop()
        if self.host.reader:
            self.host.memory()

    def mode(self, mini, focus=True):
        if self.isVisible():
            self.saved[self.mini] = self.pos()
        self.mini = mini
        for w in (self.fields, self.mic, self.stop, self.fold):
            w.setVisible(not mini)
        self.box.setObjectName("icon" if mini else "surface")
        self.box.style().polish(self.box)
        self.row.setContentsMargins(*((4, 4, 4, 4) if mini else (14, 8, 14, 8)))
        self.setFixedSize(56 if mini else 600, 56 if mini else 78)
        area = self.screen().availableGeometry()
        pos = self.saved.get(mini)
        if pos and area.contains(pos):
            self.move(pos)
        else:
            self.move(area.right()-132 if mini else area.center().x()-300, area.bottom()-self.height()-40)
        self.show()
        self.anchor()
        if not mini and focus:
            self.activateWindow()
            self.input.setFocus()

    def toggle(self):
        if self.isVisible() and not self.mini:
            self.hide()
        else:
            self.mode(False)

    def hideEvent(self, event):
        self.card.hide()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.host.stop()
            self.mode(True)

    def anchor(self):
        area = self.screen().availableGeometry()
        x = self.x() + self.width() - self.card.width()
        x = max(area.left(), min(x, area.right()-self.card.width()))
        y = self.y()-self.card.height()-10
        self.card.move(x, y if y >= area.top() else self.y()+self.height()+10)

    def sync(self):
        h = self.host
        source = h.source.currentText()
        self.input.setPlaceholderText("Tell your PC what to do" if source == "Commands" else f"Ask {source} online")
        self.input.setEnabled(h.entry.isEnabled())
        if h.listening and h.pulse.state == "Transcribing":
            self.input.setPlaceholderText(h.status.text())
        self.mic.setEnabled(h.mic.isEnabled())
        self.mic.setIcon(symbol("speaker" if h.listening else "mic", "#42e1c1"))
        text = h.pulse.state if h.busy or h.listening or h.loading else h.status.text()
        if text.startswith("Ctrl + Alt + M"):
            text = "Press Enter to run   ·   Ctrl + Alt + M to speak"
        self.hint.setText(self.hint.fontMetrics().elidedText(text, Qt.ElideRight, 380))
        messages = []
        if h.live:
            if h.hands_free:
                messages.append("Hands-free")
            scope = "All displays" if h.live.target == "desktop" else "Window"
            messages.append("Sharing " + h.live.view.app if h.live.view else f"Gemini Live · {scope} paused")
        if h.reader:
            messages.append(h.reader.error or "Local OCR")
        if h.rec.active:
            messages.append("Recording")
        if h.listening and (self.mini or not self.isVisible()):
            messages.append("Listening")
        self.notice.setText("●  " + "   ·   ".join(messages))
        self.badge.setVisible(bool(messages))
        if messages:
            self.badge.adjustSize()
            area = self.screen().availableGeometry()
            self.badge.move(area.center().x()-self.badge.width()//2, area.top()+10)

    def answer(self, title, text, said=""):
        self.said = said
        self.up.setVisible(bool(said))
        self.down.setVisible(bool(said))
        self.title.setText(title)
        self.reply.setPlainText(text)
        width = 390 if self.mini else 600
        self.reply.document().setTextWidth(width-55)
        lines = sum(1 + len(line)//(44 if self.mini else 65) for line in text.splitlines())
        self.card.setFixedSize(width, min(310, 87 + lines * 22))
        self.anchor()
        self.card.show()

    def copy(self):
        QApplication.clipboard().setText(self.reply.toPlainText())

    def rate(self, good):
        if self.said:
            message = self.host.engine.feedback(good, self.said)
            self.title.setText(message)
            self.up.hide()
            self.down.hide()
            self.host.dashboard.tell({"finished": True})

    def approve(self, reason, step):
        """Called by the engine worker. Timeouts, Escape and Stop all deny."""
        done = threading.Event()
        result = []
        self.host.events.put(("approval", (reason, step, done, result), self.host.session))
        return done.wait(90) and bool(result and result[0])

    def ask(self, reason, step, done, result):
        dialog = self.pending = QDialog(None, FLAGS)
        dialog.setWindowTitle("Prontus approval")
        layout = QVBoxLayout(surface(dialog))
        layout.setContentsMargins(20, 16, 20, 16)
        for text in (step.describe()+"?", reason):
            label = QLabel(text)
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)
        row = QHBoxLayout()
        row.addStretch()
        deny, allow = QPushButton("Don’t"), QPushButton("Do it")
        deny.setDefault(True)
        allow.setAutoDefault(False)
        allow.setObjectName("go")
        deny.clicked.connect(dialog.reject)
        allow.clicked.connect(dialog.accept)
        row.addWidget(deny)
        row.addWidget(allow)
        layout.addLayout(row)
        dialog.setFixedWidth(600)
        dialog.adjustSize()
        area = self.screen().availableGeometry()
        dialog.move(area.center().x()-300, area.bottom()-dialog.height()-135)
        timer = QTimer(dialog)
        timer.timeout.connect(dialog.reject)
        timer.start(89000)
        result.append(dialog.exec() == QDialog.Accepted)
        self.pending = None
        done.set()

    def speak(self, text):
        self.speech.set()
        if not self.host.cfg.speak or self.host.listening or self.host.live:
            return
        cancel = self.speech = threading.Event()

        def play():
            import pythoncom
            import win32com.client

            pythoncom.CoInitialize()
            try:
                voice = win32com.client.Dispatch("SAPI.SpVoice")
                if not cancel.is_set():
                    voice.Speak(text[:4000], 1 | 16)  # async, never interpret XML
                    while not voice.WaitUntilDone(60):
                        if cancel.is_set():
                            voice.Speak("", 3)
                            break
            except pythoncom.com_error:
                self.host.events.put(("speech_error", "", 0))
            finally:
                pythoncom.CoUninitialize()

        threading.Thread(target=play, daemon=True).start()

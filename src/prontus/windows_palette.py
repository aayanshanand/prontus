"""The floating Prontus command bar, reply card, enrollment checklist and session indicator."""
from __future__ import annotations

import math
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPainterPath, QPen, QPolygonF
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

from prontus import shapes, whose
from prontus.windows_shell import symbol

FLAGS = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
ACCENT = "#0e9995"
STYLE = """
QWidget{font:14px "Segoe UI";color:#f1f6f5;background:transparent}
QFrame#surface{background:rgba(16,21,24,234);border:1px solid rgba(255,255,255,44);border-radius:18px}
QFrame#icon{background:transparent;border:none;border-radius:0px}
QFrame#pill{background:rgba(16,21,24,234);border:1px solid rgba(255,255,255,44);border-radius:16px}
QLineEdit{font-size:17px;border:none;background:transparent;color:#f4f8f7;selection-background-color:#0e9995}
QPlainTextEdit{border:none;background:transparent;font-size:15px;color:#edf3f2;selection-background-color:#0e9995}
QScrollBar:vertical{background:transparent;width:6px;margin:2px 0}
QScrollBar::handle:vertical{background:rgba(255,255,255,60);border-radius:3px;min-height:20px}
QScrollBar::handle:vertical:hover{background:rgba(255,255,255,95)}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;height:0}
QLabel#hint{font-size:12px;color:rgba(235,244,242,175)}
QLabel#cardTitle{font-size:15px;font-weight:600;color:#f4f8f7}
QLabel#cardSub{font-size:12px;color:rgba(235,244,242,168)}
QLabel#dot{color:#30e0be;font-size:12px}
QPushButton{border:0;border-radius:9px;padding:6px 10px;background:rgba(255,255,255,24);color:#f1f6f5}
QPushButton:hover,QPushButton:focus{background:rgba(255,255,255,44)}
QPushButton#micOn{background:#0e9995;color:#ffffff}
QPushButton#micOn:hover{background:#14b3ae}
QPushButton#rate{background:transparent;border-radius:9px;padding:4px}
QPushButton#rate:hover{background:rgba(255,255,255,34)}
QPushButton#go{background:#0e9995;color:#ffffff;font-weight:600;padding:7px 18px}
QPushButton#go:hover{background:#14b3ae}
QPushButton#soft{background:rgba(255,255,255,26);color:#f1f6f5;padding:7px 16px}
QPushButton#soft:hover{background:rgba(255,255,255,46)}
QPushButton#badgeStop{background:rgba(255,255,255,30);color:#f4f8f7;border-radius:11px;padding:3px 12px;font-size:12px}
QPushButton#badgeStop:hover{background:rgba(255,255,255,54)}
"""


def control(key, name, fn, style=""):
    b = QPushButton(symbol(key, "#e8f2f0"), "")
    b.setToolTip(name)
    b.setAccessibleName(name)
    b.setFixedSize(34, 34)
    b.setCursor(Qt.PointingHandCursor)
    if style:
        b.setObjectName(style)
    b.clicked.connect(fn)
    return b


def polish(widget, name):
    widget.setObjectName(name)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class BarFrame(QFrame):
    """Glass surface with the rotating conic teal/orange edge glow while thinking or working."""

    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setObjectName("surface")
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update)

    def showEvent(self, event):
        self.clock.start(40 if self.host.pulse.animate else 300)

    def hideEvent(self, event):
        self.clock.stop()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.objectName() != "surface" or not self.host.pulse.animate:
            return
        if not (self.host.busy or self.host.loading):
            return
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            angle = -(time.monotonic() * 200.0) % 360.0
            grad = QConicalGradient(rect.center(), angle)
            clear = QColor.fromRgbF(*shapes.LIGHT, 0.0)
            grad.setColorAt(0.0, clear)
            grad.setColorAt(0.62, clear)
            grad.setColorAt(0.90, QColor.fromRgbF(*shapes.LIGHT, 0.95))
            grad.setColorAt(0.985, QColor.fromRgbF(*shapes.WARM, 1.0))
            grad.setColorAt(1.0, clear)
            pen = QPen(grad, 2.5)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.addRoundedRect(rect, 17, 17)
            painter.drawPath(path)


def surface(widget, name="surface", frame=None):
    widget.setAttribute(Qt.WA_TranslucentBackground)
    widget.setStyleSheet(STYLE)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    box = frame or QFrame()
    box.setObjectName(name)
    layout.addWidget(box)
    return box


def _along(values, u):
    f = min(0.9999, max(0.0, u)) * (len(values) - 1)
    i = int(f)
    w = f - i
    c = w * w * (3 - 2 * w)
    return values[i] + (values[i + 1] - values[i]) * c


class Mark(QWidget):
    def __init__(self, palette):
        super().__init__()
        self.palette = palette
        self.setFixedSize(48, 48)
        self.setToolTip("Open Prontus • Click to expand, drag to move")
        self.setCursor(Qt.PointingHandCursor)
        self.points = shapes.SHAPES["arrow"]
        self.dot = shapes.DOTS["arrow"]
        self.result = 0.0
        self.stopped = 0.0
        self.asking = False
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

    def _shape(self, now):
        h = self.palette.host
        if self.asking:
            return "stem"
        if h.busy or h.loading:
            return "needle"
        if now < self.stopped:
            return "square"
        if now < self.result:
            return "tick"
        return "arrow"

    def paintEvent(self, event):
        h = self.palette.host
        now = time.monotonic()
        key = self._shape(now)
        animate = h.pulse.animate

        def mix(a, b):
            return tuple(x + (y - x) * (0.28 if animate else 1.0) for x, y in zip(a, b, strict=True))

        self.points = [mix(p, q) for p, q in zip(self.points, shapes.SHAPES[key], strict=True)]
        target_dot = shapes.DOTS[key]
        self.dot = mix(self.dot, target_dot)
        dx = dy = angle = 0.0
        scale = 1.0
        dot_y = 0.0
        dot_scale = 1.0
        if animate:
            if key == "needle":
                angle = -_along([0, 143, 120, 126, 40, 63, 57, 252, 223, 232, 372, 355, 360], (now / 3.2) % 1.0)
            elif key == "stem":
                u = (now / 0.9) % 1.0
                dot_y = 4.2 * max(0.0, math.sin(u * math.pi * 1.6))
                dy = -1.8 * max(0.0, math.sin(u * math.pi * 1.6 - 0.9))
            elif key == "tick":
                scale = _along([0.78, 1.14, 0.96, 1.0, 1.0], max(0.0, 1.0 - (self.result - now) / 0.5))
            elif key == "square":
                dx = _along([0, -3.5, 3.5, -2.0, 1.2, 0.0], max(0.0, 1.0 - (self.stopped - now) / 0.45))
            elif h.listening:
                dot_scale = 1.0 + 0.16 * max(0.0, math.sin((now % 2.4) / 0.8 * math.pi)) + 0.55 * h.pulse.level
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.translate(24 + dx, 24 + dy)
            if angle:
                painter.rotate(angle)
            if scale != 1.0:
                painter.scale(scale, scale)
            painter.translate(-24, -24)
            pts = [QPointF(x, 48 - y) for x, y in self.points]
            # Subtle shadow beneath the paper-plane fold so the borderless icon pops over any wallpaper.
            shadow = QColor(0, 0, 0, 88)
            painter.save()
            painter.translate(0, 2.2)
            painter.setBrush(shadow)
            painter.setPen(QPen(shadow, shapes.ROUND, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolygon(QPolygonF(pts))
            painter.restore()
            for side, color in ((pts[:5], shapes.DEEP), (pts[4:] + pts[:1], shapes.LIGHT)):
                tint = QColor.fromRgbF(*color)
                painter.setBrush(tint)
                pen = QPen(tint, shapes.ROUND)
                pen.setJoinStyle(Qt.RoundJoin)
                painter.setPen(pen)
                painter.drawPolygon(QPolygonF(side))
            x, y, r = self.dot
            radius = max(0.0, r * dot_scale)
            if radius > 0.2:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor.fromRgbF(*shapes.WARM))
                painter.drawEllipse(QPointF(x, 48 - y - dot_y), radius, radius)


class Palette(QWidget):
    def __init__(self, host):
        super().__init__(None, FLAGS)
        self.host = host
        self.mini = False
        self.setWindowTitle("Prontus bar")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.box = surface(self, "surface", BarFrame(host))
        self.row = QHBoxLayout(self.box)
        self.mark = Mark(self)
        self.row.addWidget(self.mark)
        self.fields = QWidget()
        fields = QVBoxLayout(self.fields)
        fields.setContentsMargins(4, 0, 4, 0)
        fields.setSpacing(1)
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
        self.mic = control("mic", "Microphone on or off", host.talk)
        self.stop = control("stop", "Stop. Esc twice does the same", host.stop)
        self.fold = control("hide", "Shrink to the small icon", lambda: self.mode(True))
        for b in (self.mic, self.stop, self.fold):
            self.row.addWidget(b)
        self.row.setSpacing(6)

        # Clean borderless reply bubble above the bar (thumbs up/down at bottom-right).
        self.card = QWidget(None, FLAGS)
        self.card.setAttribute(Qt.WA_ShowWithoutActivating)
        col = QVBoxLayout(surface(self.card))
        col.setContentsMargins(18, 12, 14, 10)
        col.setSpacing(6)
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setWordWrap(True)
        self.title.setObjectName("cardSub")
        self.title.hide()
        self.reply = QPlainTextEdit()
        self.reply.setReadOnly(True)
        col.addWidget(self.title)
        col.addWidget(self.reply, 1)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(4)
        foot.addStretch()
        self.up = control("up", "That was right", lambda: self.rate(True), "rate")
        self.down = control("down", "That was wrong", lambda: self.rate(False), "rate")
        self.copy_btn = control("copy", "Copy reply", self.copy, "rate")
        self.close_btn = control("close", "Dismiss", self.card.hide, "rate")
        for b in (self.up, self.down, self.copy_btn, self.close_btn):
            b.setFixedSize(28, 28)
            foot.addWidget(b)
        col.addLayout(foot)
        self.card_timer = QTimer(self.card)
        self.card_timer.setSingleShot(True)
        self.card_timer.timeout.connect(self.card.hide)

        # Voice enrollment checklist card matching macOS "Read these aloud, one at a time".
        self.lesson_card = QWidget(None, FLAGS)
        self.lesson_card.setAttribute(Qt.WA_ShowWithoutActivating)
        lcol = QVBoxLayout(surface(self.lesson_card))
        lcol.setContentsMargins(18, 14, 18, 14)
        lcol.setSpacing(8)
        lhead = QHBoxLayout()
        self.lesson_title = QLabel("Read these aloud, one at a time")
        self.lesson_title.setObjectName("cardTitle")
        self.lesson_sub = QLabel()
        self.lesson_sub.setTextFormat(Qt.PlainText)
        self.lesson_sub.setWordWrap(True)
        self.lesson_sub.setObjectName("cardSub")
        lhead.addWidget(self.lesson_title, 1)
        lhead.addWidget(self.lesson_sub)
        lcol.addLayout(lhead)
        self.lesson_rows = []
        for sentence in whose.SENTENCES:
            line = QHBoxLayout()
            line.setSpacing(9)
            dot = QLabel("○")
            dot.setFixedWidth(16)
            dot.setStyleSheet("color:#6f807d;font-size:13px")
            text = QLabel(sentence)
            text.setTextFormat(Qt.PlainText)
            text.setWordWrap(True)
            line.addWidget(dot)
            line.addWidget(text, 1)
            lcol.addLayout(line)
            self.lesson_rows.append((dot, text))
        lfoot = QHBoxLayout()
        stop_btn = QPushButton("Stop")
        stop_btn.setObjectName("soft")
        stop_btn.setCursor(Qt.PointingHandCursor)
        stop_btn.clicked.connect(host.stop)
        lfoot.addWidget(stop_btn)
        lfoot.addStretch()
        lcol.addLayout(lfoot)

        # Compact caption bubble beside the small icon (heard text / status).
        self.caption_box = QWidget(None, FLAGS | Qt.WindowDoesNotAcceptFocus)
        self.caption_box.setAttribute(Qt.WA_ShowWithoutActivating)
        ccol = QVBoxLayout(surface(self.caption_box))
        ccol.setContentsMargins(13, 8, 13, 8)
        ccol.setSpacing(2)
        self.heard_label = QLabel()
        self.heard_label.setTextFormat(Qt.PlainText)
        self.heard_label.setWordWrap(True)
        self.heard_label.setStyleSheet("font-size:13px;color:#f3f7f6")
        self.doing_label = QLabel()
        self.doing_label.setTextFormat(Qt.PlainText)
        self.doing_label.setWordWrap(True)
        self.doing_label.setObjectName("cardSub")
        ccol.addWidget(self.heard_label)
        ccol.addWidget(self.doing_label)
        self.caption_fade = QTimer(self.caption_box)
        self.caption_fade.setSingleShot(True)
        self.caption_fade.timeout.connect(self.caption_box.hide)

        # Top-center sharing/recording/OCR pill.
        self.badge = QWidget(None, FLAGS | Qt.WindowDoesNotAcceptFocus)
        badge = QHBoxLayout(surface(self.badge, "pill"))
        badge.setContentsMargins(14, 4, 6, 4)
        badge.setSpacing(8)
        dot = QLabel("●")
        dot.setObjectName("dot")
        badge.addWidget(dot)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.PlainText)
        self.notice.setStyleSheet("font-size:13px;font-weight:500")
        badge.addWidget(self.notice)
        end = QPushButton("Stop")
        end.setObjectName("badgeStop")
        end.setFixedHeight(22)
        end.setCursor(Qt.PointingHandCursor)
        end.clicked.connect(self.stop_capture)
        badge.addWidget(end)
        self.badge.setFixedHeight(32)

        self.saved = {}
        self.said = ""
        self.target = QWidget(None, FLAGS | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.target.setAttribute(Qt.WA_TranslucentBackground)
        self.target.setAttribute(Qt.WA_ShowWithoutActivating)
        self.ring = QFrame(self.target)
        self.ring.setStyleSheet("border:3px solid #39dbbc;border-radius:9px;background:rgba(30,200,170,28)")
        self.caption = QLabel(self.target)
        self.caption.setTextFormat(Qt.PlainText)
        self.caption.setStyleSheet("background:#0c1e20;color:#eafff9;border:1px solid #0e9995;padding:6px 10px;border-radius:9px")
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
            self.target.setGeometry(area.x() + x - 4, area.y() + y - (40 if above else 4),
                                    max(w + 8, self.caption.width()), h + 46)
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
        polish(self.box, "icon" if mini else "surface")
        self.row.setContentsMargins(*((4, 4, 4, 4) if mini else (12, 8, 12, 8)))
        self.setFixedSize(56 if mini else 600, 56 if mini else 74)
        area = self.screen().availableGeometry()
        pos = self.saved.get(mini)
        if pos and area.contains(pos):
            self.move(pos)
        else:
            self.move(area.right() - 88 if mini else area.center().x() - 300,
                      area.bottom() - self.height() - (32 if mini else 34))
        self.show()
        self.anchor()
        if not mini:
            self.caption_box.hide()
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
        self.caption_box.hide()
        self.lesson_card.hide()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.host.stop()
            self.mode(True)

    def _place_above(self, widget):
        area = self.screen().availableGeometry()
        x = self.x() + self.width() - widget.width()
        x = max(area.left() + 8, min(x, area.right() - widget.width() - 8))
        y = self.y() - widget.height() - 10
        widget.move(x, y if y >= area.top() + 8 else self.y() + self.height() + 10)

    def anchor(self):
        self._place_above(self.card)
        if self.lesson_card.isVisible():
            self._place_above(self.lesson_card)
        if self.caption_box.isVisible():
            area = self.screen().availableGeometry()
            x = self.x() - self.caption_box.width() - 10
            if x < area.left() + 8:
                x = self.x() + self.width() + 10
            y = self.y() + (self.height() - self.caption_box.height()) // 2
            self.caption_box.move(x, max(area.top() + 8, min(y, area.bottom() - self.caption_box.height() - 8)))

    def say_caption(self, doing="", heard="", seconds=4.0):
        if not self.mini or not self.isVisible():
            return
        self.heard_label.setText(heard[:185])
        self.heard_label.setVisible(bool(heard))
        self.doing_label.setText(doing[:140])
        self.doing_label.setVisible(bool(doing))
        if not (heard or doing):
            self.caption_box.hide()
            return
        self.caption_box.setMaximumWidth(310)
        self.caption_box.adjustSize()
        self.caption_box.show()
        self.anchor()
        self.caption_fade.start(int(seconds * 1000))

    def show_lesson(self, at, problem=""):
        total = len(whose.SENTENCES)
        done = at >= total
        self.lesson_title.setText("I know your voice now" if done else "Read these aloud, one at a time")
        self.lesson_sub.setText(
            "Say “forget my voice” to undo it." if done else (problem or f"{at} of {total}")
        )
        for index, (dot, text) in enumerate(self.lesson_rows):
            if index < at:
                dot.setText("✓")
                dot.setStyleSheet("color:#48dfbf;font-size:13px;font-weight:700")
                text.setStyleSheet("color:rgba(235,244,242,155);font-size:13px")
            elif index == at:
                dot.setText("●")
                dot.setStyleSheet("color:#30e0be;font-size:12px")
                text.setStyleSheet("color:#ffffff;font-size:13px;font-weight:600")
            else:
                dot.setText("○")
                dot.setStyleSheet("color:#6f807d;font-size:12px")
                text.setStyleSheet("color:rgba(235,244,242,175);font-size:13px")
        if not self.isVisible():
            self.mode(False, False)
        self.lesson_card.setFixedWidth(560 if not self.mini else 400)
        self.lesson_card.adjustSize()
        self.caption_box.hide()
        self.card.hide()
        self._place_above(self.lesson_card)
        self.lesson_card.show()
        if done:
            QTimer.singleShot(8000, self.lesson_card.hide)

    def sync(self):
        h = self.host
        source = h.source.currentText()
        self.input.setPlaceholderText("Tell your PC what to do" if source == "Commands" else f"Ask {source} online")
        self.input.setEnabled(h.entry.isEnabled())
        if h.listening and h.pulse.state == "Transcribing":
            self.input.setPlaceholderText(h.status.text())
        self.mic.setEnabled(h.mic.isEnabled())
        self.mic.setIcon(symbol("mic", "#ffffff" if h.listening else "#e8f2f0"))
        target_name = "micOn" if h.listening else ""
        if self.mic.objectName() != target_name:
            polish(self.mic, target_name)
        text = h.pulse.state if h.busy or h.listening or h.loading else h.status.text()
        if h.listening and h.status.text() and not h.status.text().startswith(("Preparing microphone", "Microphone on.")):
            text = h.status.text()
        if text.startswith("Ctrl + Alt + M"):
            text = "Return to run. Esc twice to stop."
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
        self.notice.setText("   ·   ".join(messages))
        self.badge.setVisible(bool(messages))
        if messages:
            self.badge.adjustSize()
            area = self.screen().availableGeometry()
            self.badge.move(area.center().x() - self.badge.width() // 2, area.top() + 10)

    def answer(self, title, text, said=""):
        self.said = said
        show_title = bool(title and title not in {"Prontus", ""})
        self.title.setText(title)
        self.title.setVisible(show_title)
        self.up.setVisible(bool(said))
        self.down.setVisible(bool(said))
        self.reply.setPlainText(text)
        self.reply.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        width = 390 if self.mini else 600
        self.reply.document().setTextWidth(width - 48)
        metrics = self.reply.fontMetrics()
        line_h = max(20, metrics.lineSpacing())
        wrap_w = max(120, width - 52)
        lines = sum(max(1, math.ceil(metrics.horizontalAdvance(line) / wrap_w)) for line in text.splitlines()) or 1
        body_h = max(int(self.reply.document().size().height()), lines * line_h + 10)
        height = min(380, body_h + 62 + (24 if show_title else 0))
        self.card.setFixedSize(width, height)
        self.lesson_card.hide()
        self.anchor()
        self.card.show()
        self.card_timer.start(int(min(12 + len(text) / 14, 75) * 1000))

    def copy(self):
        QApplication.clipboard().setText(self.reply.toPlainText())

    def rate(self, good):
        if self.said:
            message = self.host.engine.feedback(good, self.said)
            if not good:
                message = "Sorry. Tell me what you meant, like: no, I meant open Notepad. I will remember it."
            self.title.setText(message)
            self.title.show()
            self.card.setFixedHeight(min(380, self.card.height()+48))
            self.anchor()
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
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(6)
        head = QLabel(step.describe() + "?")
        head.setTextFormat(Qt.PlainText)
        head.setObjectName("cardTitle")
        head.setWordWrap(True)
        sub = QLabel(reason)
        sub.setTextFormat(Qt.PlainText)
        sub.setObjectName("cardSub")
        sub.setWordWrap(True)
        layout.addWidget(head)
        layout.addWidget(sub)
        layout.addSpacing(6)
        row = QHBoxLayout()
        row.addStretch()
        deny, allow = QPushButton("Don’t"), QPushButton("Do it")
        deny.setObjectName("soft")
        deny.setDefault(True)
        deny.setCursor(Qt.PointingHandCursor)
        allow.setAutoDefault(False)
        allow.setObjectName("go")
        allow.setCursor(Qt.PointingHandCursor)
        deny.clicked.connect(dialog.reject)
        allow.clicked.connect(dialog.accept)
        row.addWidget(deny)
        row.addWidget(allow)
        layout.addLayout(row)
        dialog.setFixedWidth(min(600, self.screen().availableGeometry().width() - 16))
        dialog.adjustSize()
        # Execution hides the palette to leave the target app in front. Restore
        # it without taking focus while the user reviews this step.
        was_hidden = not self.isVisible()
        if was_hidden:
            self.mode(False, False)
        self._place_above(dialog)
        self.mark.asking = True
        self.mark.update()
        timer = QTimer(dialog)
        timer.timeout.connect(dialog.reject)
        timer.start(89000)
        result.append(dialog.exec() == QDialog.Accepted)
        if was_hidden:
            self.hide()
        self.mark.asking = False
        self.mark.update()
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

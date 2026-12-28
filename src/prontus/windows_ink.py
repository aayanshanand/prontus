"""Transparent drawing surface and click-through planner annotations for Windows."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QPushButton, QWidget

from prontus import artist, strokes
from prontus.backends.windows_desktop import destination
from prontus.types import Rect

FLAGS = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
COLORS = ("#36e5c0", "#ffad38", "#ff687e", "#ffffff", "#182120")


class Ink(QWidget):
    def __init__(self):
        super().__init__(None, FLAGS)
        self.setWindowTitle("Prontus drawing")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)
        self.lines = []
        self.undone = []
        self.marks = []
        self.color = COLORS[0]
        self.width_px = 4
        self.active = False
        self.editing = False
        self.expire = QTimer(self)
        self.expire.setSingleShot(True)
        self.expire.timeout.connect(self.clear_marks)
        self.toolbar = QFrame(self)
        self.toolbar.setStyleSheet("""
            QFrame{background:#192322;border:1px solid #45524e;border-radius:16px}
            QPushButton{background:transparent;color:#eff6f5;font:14px 'Segoe UI';border:0;
                        padding:7px 10px;border-radius:10px}
            QPushButton:hover,QPushButton:focus{background:#314e48}""")
        row = QHBoxLayout(self.toolbar)
        row.setContentsMargins(12, 7, 12, 7)
        for color in COLORS:
            button = QPushButton()
            button.setAccessibleName("Ink " + color)
            button.setFixedSize(23, 23)
            button.setStyleSheet(f"background:{color}; border:1px solid #889997;border-radius:11px")
            button.clicked.connect(lambda checked=False, tint=color: self.select(tint))
            row.addWidget(button)
        self.size_button = QPushButton("4 px")
        self.size_button.clicked.connect(self.change_size)
        row.addWidget(self.size_button)
        for title, action in (("Undo", self.undo), ("Redo", self.redo), ("Clear", self.clear),
                              ("Save PNG", self.save), ("Done", self.dismiss)):
            button = QPushButton(title)
            button.clicked.connect(action)
            row.addWidget(button)
        self.toolbar.adjustSize()
        self.toolbar.hide()

    def select(self, color):
        self.color = color

    def change_size(self):
        self.width_px = {4: 8, 8: 14, 14: 2, 2: 4}[self.width_px]
        self.size_button.setText(f"{self.width_px} px")

    def open_on(self, screen, editing):
        if self.isVisible() and self.editing and not editing:
            return
        self.editing = editing
        self.setWindowFlags(FLAGS if editing else FLAGS | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_ShowWithoutActivating, not editing)
        self.setGeometry(screen.geometry())
        self.toolbar.setVisible(editing)
        self.toolbar.move(max(0, (self.width()-self.toolbar.width())//2), 56)
        self.show()
        if editing:
            self.activateWindow()
            self.setFocus()

    def begin(self):
        self.expire.stop()
        self.open_on(QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen(), True)

    def dismiss(self):
        self.expire.stop()
        self.active = self.editing = False
        self.lines.clear()
        self.undone.clear()
        self.marks.clear()
        self.hide()

    def clear_marks(self):
        self.marks.clear()
        if not self.editing:
            self.hide()
        self.update()

    def clear(self):
        self.lines.clear()
        self.undone.clear()
        self.clear_marks()

    def undo(self):
        if self.lines:
            self.undone.append(self.lines.pop())
            self.update()

    def redo(self):
        if self.undone:
            self.lines.append(self.undone.pop())
            self.update()

    def mousePressEvent(self, event):
        if self.editing and event.button() == Qt.LeftButton:
            self.lines.append((self.color, self.width_px, [event.position()]))
            self.active = True
            self.undone.clear()
            self.update()

    def mouseMoveEvent(self, event):
        if self.active and self.lines:
            self.lines[-1][2].append(event.position())
            self.update()

    def mouseReleaseEvent(self, event):
        if self.active:
            self.mouseMoveEvent(event)
        self.active = False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.dismiss()
        elif event.modifiers() & Qt.ControlModifier:
            action = {Qt.Key_Z: self.undo, Qt.Key_Y: self.redo, Qt.Key_S: self.save}.get(event.key())
            if action:
                action()

    def mark(self, step):
        if self.editing:
            return
        if step.kind == "sketch":
            screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            shapes, w, h = artist.read(step.text)
            area = Rect(0, 0, screen.size().width(), screen.size().height())
            self.marks.append(("sketch", artist.placed(shapes, w, h, area)))
        else:
            if not step.area:
                return
            for screen in QApplication.screens():
                area, scale = screen.geometry(), screen.devicePixelRatio()
                x, y = step.area.center
                if 0 <= x-area.x() < area.width()*scale and 0 <= y-area.y() < area.height()*scale:
                    break
            else:
                return

            def box(r):
                if r:
                    return ((r.x-area.x())/scale, -(r.y-area.y()+r.h)/scale, r.w/scale, r.h/scale)
                return None

            start, end = box(step.area), box(step.beyond)
            paths = [] if step.keys in {"note", "spotlight"} else strokes.lines(step.keys, start, end)
            self.marks.append(("draw", (paths, end or start, step.text, step.keys)))
        self.open_on(screen, False)
        self.expire.start(12000 if step.kind == "sketch" else 6000)
        self.update()

    @staticmethod
    def stroke(painter, color, width, points):
        painter.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        if len(points) == 1:
            painter.drawPoint(points[0])
            return
        path = QPainterPath(points[0])
        for a, b in zip(points[1:], points[2:], strict=False):
            path.quadTo(a, (a+b)/2)
        path.lineTo(points[-1])
        painter.drawPath(path)

    def paint_ink(self, painter):
        painter.setRenderHint(QPainter.Antialiasing)
        for kind, data in self.marks:
            if kind == "sketch":
                for shape in data:
                    painter.setBrush(QColor.fromRgbF(*shape.fill) if shape.fill else Qt.NoBrush)
                    painter.setPen(QPen(QColor.fromRgbF(*shape.stroke), shape.width) if shape.stroke else Qt.NoPen)
                    path = QPainterPath()
                    for line in shape.lines:
                        if line:
                            path.moveTo(*line[0])
                            for point in line[1:]:
                                path.lineTo(*point)
                    painter.drawPath(path)
                continue
            paths, (x, y, w, h), note, shape = data
            if shape == "spotlight":
                path = QPainterPath()
                path.addRect(QRectF(self.rect()))
                path.addRoundedRect(QRectF(x-5, -y-h-5, w+10, h+10), 8, 8)
                painter.fillPath(path, QColor(0, 0, 0, 135))
            for line in paths:
                pts = [QPointF(a, -b) for a, b in line]
                self.stroke(painter, "#40ffa62b", 11, pts)
                self.stroke(painter, COLORS[1], 4, pts)
            if note:
                width = min(405, painter.fontMetrics().horizontalAdvance(note)+24)
                rect = QRectF(max(0, min(x, self.width()-width)), max(0, min(-y+14, self.height()-90)), width, 80)
                painter.setBrush(QColor(10, 26, 28, 242))
                painter.setPen(QPen(QColor(14, 153, 149, 180), 1))
                painter.drawRoundedRect(rect, 11, 11)
                painter.setPen(QColor("white"))
                painter.drawText(rect.adjusted(12, 6, -12, -6), Qt.AlignVCenter | Qt.TextWordWrap, note)
        for line in self.lines:
            self.stroke(painter, *line)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            if self.editing:
                # Alpha zero is mouse-transparent on Windows layered windows.
                painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
            self.paint_ink(painter)

    def image(self):
        image = QImage(self.size()*self.devicePixelRatioF(), QImage.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(self.devicePixelRatioF())
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            self.paint_ink(painter)
        return image

    def save(self):
        from PySide6.QtWidgets import QMessageBox

        try:
            path = destination("png")
            if not self.image().save(str(path)):
                raise OSError("Could not write PNG")
            QMessageBox.information(self, "Drawing saved", f"Transparent ink only\n{path}")
        except OSError as exc:
            QMessageBox.warning(self, "Could not save drawing", str(exc))

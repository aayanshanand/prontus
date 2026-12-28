"""Interactive local microphone check. No command dispatch, audio files or network calls."""
import queue
import re
import sys
import time

import sounddevice as sd
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout

from prontus import config
from prontus.windows_voice import Dictation


class Check(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Prontus • Local microphone test")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setMinimumWidth(435)
        self.setStyleSheet("QDialog{background:#181c1d} QLabel{color:#eaf5f3;font:15px 'Segoe UI'}"
                           "QPushButton{background:#41dbbf;border-radius:8px;padding:9px;font-weight:600}"
                           "QProgressBar::chunk{background:#41dbbf}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(14)
        layout.addWidget(QLabel(sd.query_devices(kind="input")["name"]))
        layout.addWidget(QLabel("Say “Open Notepad” when Listening appears.\nNothing will run. Audio stays in memory."))
        self.message = QLabel("Preparing offline recognition…")
        self.meter = QProgressBar()
        self.meter.setTextVisible(False)
        self.btn = QPushButton("Start 12-second test")
        for widget in (self.message, self.meter, self.btn):
            layout.addWidget(widget)
        self.btn.clicked.connect(self.begin)
        self.btn.setEnabled(False)
        self.q = queue.Queue()
        self.session = 0
        self.until = 0
        self.listener = None
        self.passed = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)
        QTimer.singleShot(100, self.prepare)

    def prepare(self):
        self.listener = Dictation(config.load(), ["Notepad"], self.q)
        self.btn.setEnabled(True)
        self.message.setText("Ready • click Start to use your microphone")

    def begin(self):
        self.session += 1
        self.until = time.monotonic() + 12
        self.listener.start(self.session)
        self.btn.setEnabled(False)
        self.message.setText("Opening microphone…")

    def finish(self, message):
        self.listener.stop()
        self.until = 0
        self.session += 1
        self.message.setText(message)
        self.btn.setEnabled(not self.passed)
        self.meter.setValue(0)
        print(message, flush=True)
        if self.passed:
            QTimer.singleShot(1800, self.accept)

    def tick(self):
        if self.until and time.monotonic() > self.until:
            self.finish("Timed out. Try again.")
        while not self.q.empty():
            kind, value, token = self.q.get()
            if token != self.session:
                continue
            if kind == "ready":
                self.message.setText("Listening • say “Open Notepad” now")
                print("Microphone opened", flush=True)
            elif kind == "level":
                self.meter.setValue(min(100, int(100 * value)))
            elif kind == "decoding":
                self.message.setText("Microphone off • checking phrase…")
                self.until = time.monotonic() + 45
            elif kind == "heard":
                self.passed = "opennotepad" in re.sub("[^a-z]", "", value.lower())
                self.finish("PASS • recognized Open Notepad" if self.passed else "Speech detected. Phrase did not match.")
            elif kind == "error":
                self.finish("Could not recognize speech. Try again.")


if __name__ == "__main__":
    app = QApplication([])
    dialog = Check()
    dialog.exec()
    if dialog.listener:
        dialog.listener.stop()
    sys.exit(0 if dialog.passed else 1)

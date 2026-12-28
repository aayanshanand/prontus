"""Qt controls shared by the palette and tray."""
from __future__ import annotations

import threading
import time

import win32gui
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
)

from prontus import whose, windows_ai, windows_keys, windows_screen
from prontus.windows_shell import button, symbol


class Assistant:
    def tools(self, layout, row):
        self.owner = whose.Whose(self.cfg.home)
        self.reader = self.live = None
        self.live_id = 0
        self.hands_free = False
        self.listen_next = False
        self.enrolling = False
        self.source = QComboBox()
        self.source.setAccessibleName("Request destination")
        self.source.addItems(["Commands", "OpenAI", "Gemini"])
        self.source.setToolTip("Commands use your configured planner. Cloud questions send the entered text.")
        self.entry.addAction(symbol("search"), QLineEdit.LeadingPosition)
        self.entry.setClearButtonEnabled(True)
        self.entry.setPlaceholderText("Ask a question or type a command…")
        self.entry.setMaxLength(4000)
        line = row()
        line.addWidget(self.source)
        self.share = button(" Share screen", "screen", self.sharing)
        self.scan = button(" Screen memory", "scan", self.memory)
        for item in (self.share, self.scan, button(" Voice ID", "speaker", self.voice_id),
                     button(" Keys", "key", self.providers)):
            line.addWidget(item)
        self.source.currentIndexChanged.connect(self.destination)
        self.source.setMinimumWidth(135)
        self.answer_label = self.label("Reply", "section")
        info = row()
        info.addWidget(self.answer_label)
        info.addStretch()
        self.find = QLineEdit()
        self.find.setAccessibleName("Search replies and screen memory")
        self.find.setPlaceholderText("Find in reply")
        self.find.setClearButtonEnabled(True)
        self.find.setObjectName("find")
        self.find.setMaximumWidth(218)
        self.find.textEdited.connect(self.search_reply)
        self.find.returnPressed.connect(lambda: self.search_reply(self.find.text(), True))
        info.addWidget(self.find)
        self.fallback = button(" Ask Gemini instead", "spark", self.try_gemini)
        self.fallback.hide()
        self.entry.textChanged.connect(self.fallback.hide)
        self.source.currentIndexChanged.connect(self.fallback.hide)
        info.addWidget(self.fallback)
        self.history = button(" Recent text", "scan", self.recent, "plain")
        info.addWidget(self.history)
        self.reply = QPlainTextEdit()
        self.reply.setReadOnly(True)
        self.reply.setAccessibleName("Assistant reply")
        self.reply.setPlaceholderText("Answers and results appear here.")
        self.reply.setMinimumHeight(95)
        self.reply.setMaximumHeight(215)
        info.addWidget(button("", "copy", lambda: QApplication.clipboard().setText(self.reply.toPlainText()), "plain"))
        layout.addWidget(self.reply)
        self.session_status = self.label("")
        self.session_status.setWordWrap(True)
        self.session_status.hide()
        layout.addWidget(self.session_status)
        self.monitor = QTimer(self)
        self.monitor.timeout.connect(self.indicators)
        self.monitor.start(500)

    def destination(self):
        source = self.source.currentText()
        self.go.setText(" Run" if source == "Commands" else " Ask")
        self.entry.setPlaceholderText("Type a command, like “open Notepad”" if source == "Commands"
                                      else f"Ask {source} • sends this text to {source}")
        mode = "Built-in commands" if self.cfg.planner == "none" else "Offline" if self.cfg.offline else "Planner enabled"
        self.connection.setText(mode if source == "Commands" else source + " • Online")

    def respond(self, title, text, said=""):
        if not self.isVisible() and not self.quitting:
            if not self.floating.isVisible():
                self.floating.mode(False, False)
            self.floating.answer(title, text, said)
        self.answer_label.setText(title)
        self.reply.setPlainText(text)
        self.find.clear()

    def search_reply(self, text, again=False):
        cursor = self.reply.textCursor()
        if not again:
            cursor.setPosition(0)
            self.reply.setTextCursor(cursor)
        if text and not self.reply.find(text):
            cursor.setPosition(0)
            self.reply.setTextCursor(cursor)
            self.reply.find(text)

    def providers(self):
        if self.live:
            self.end_live()
        if windows_keys.Keys(self).exec():
            self.status.setText("Provider settings saved for this Windows account.")

    def voice_id(self):
        if self.loading or self.busy or self.listening or self.live:
            self.status.setText("Finish the current session before changing your voice profile.")
            return
        if self.enrolling:
            self.owner.lessons = None
            self.enrolling = False
            self.source.setEnabled(True)
            self.respond("Voice ID", "Enrollment cancelled. No new profile saved.")
            return
        if self.owner.has_profile:
            if QMessageBox.question(self, "Voice ID", "Forget your saved voice profile and accept any speaker?",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                self.owner.forget()
                self.respond("Voice ID", "Voice profile deleted.")
            return
        if QMessageBox.question(self, "Enroll your voice",
                                "Read eight sentences, one at a time. Only numeric voice features are kept locally. "
                                "Voice matching can make mistakes and is not a security login. Continue?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.source.setCurrentIndex(0)
        self.source.setEnabled(False)
        self.enrolling = True
        if not self.owner.on:
            self.set_option("own_voice", True)
        self.entry.clear()
        self.owner.begin()
        self.hide()
        self.floating.mode(False)
        self.lesson("")

    def lesson(self, feedback):
        self.silence()
        self.state()
        if self.owner.lessons is None:
            self.enrolling = False
            self.source.setEnabled(True)
            self.respond("Voice ID", "Enrollment complete. Spoken requests now require a matching voice.")
            self.floating.show_lesson(len(whose.SENTENCES))
            return
        n = len(self.owner.lessons)
        self.answer_label.setText(f"Voice ID  •  {n + 1} of {len(whose.SENTENCES)}")
        self.reply.setPlainText((feedback + "\n" if feedback else "") + "Press the microphone, then read aloud\n\n"
                                + whose.SENTENCES[n])
        self.floating.show_lesson(n, feedback)
        self.status.setText(feedback or "Read the next sentence")

    def memory(self):
        if self.reader:
            self.reader.stop()
            self.engine.witness = self.reader = None
            self.scan.setText(" Screen memory")
            if self.answer_label.text().startswith("Screen memory"):
                self.respond("Screen memory off", "Cleared recent screen text.")
            self.indicators()
            return
        if QMessageBox.question(self, "Enable screen memory?",
                                "Read active windows locally with Windows OCR until switched off. Text stays in memory "
                                "for up to ten minutes. Sensitive content can appear. No automatic cloud upload.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.reader = windows_screen.Reader(self.engine.backend)
        self.engine.witness = self.reader
        self.reader.start()
        self.scan.setText(" Stop OCR")
        self.indicators()

    def recent(self):
        if not self.reader:
            self.respond("Screen memory off", "Turn on Screen memory, then switch to the window you want to read.")
            return
        text = self.reader.recent("what happened earlier", "", "")
        self.respond("Screen memory • Last 10 min", "\n\n".join(text) or self.reader.error or "Waiting for a stable window.")

    def indicators(self):
        notices = []
        if self.live:
            if (self.hands_free and self.listen_next and not (self.loading or self.listening or self.busy)
                    and self.live.on and self.live.view and self.live.last_frame and not self.live.talking):
                self.listen_next = False
                self.talk()
            if not self.live.on:
                notices.append("Gemini Live • Connecting")
            elif not self.live.view:
                notices.append("Gemini Live • Capture paused")
            else:
                notices.append("Sharing with Gemini • " + self.live.view.app)
        if self.reader:
            notices.append(self.reader.error or "Local OCR on")
        if self.owner.has_profile and self.owner.on:
            notices.append("Voice ID on")
        self.session_status.setText("    ·    ".join(notices))
        self.session_status.setVisible(bool(notices))
        self.tray.setToolTip(" • ".join([self.cfg.name, self.pulse.state, *notices])[:120])
        if self.live:
            self.tray.setIcon(symbol("screen", "#f09822"))

    def sharing(self, desktop=False):
        if self.live:
            self.end_live()
            return
        if self.busy or self.enrolling or self.listening or self.loading:
            return
        key = windows_keys.read("Gemini")
        if not key:
            self.providers()
            key = windows_keys.read("Gemini")
            if not key:
                return
        choices = windows_screen.available_windows()
        choices.append(("Entire desktop • all displays", "desktop"))
        labels = [f"{i+1}   {name[:95]}" for i, (name, _) in enumerate(choices)]
        if desktop:
            target = "desktop"
        else:
            picked, ok = QInputDialog.getItem(self, "Gemini Live", "Choose what to share", labels, 0, False)
            if not ok:
                return
            target = choices[labels.index(picked)][1]
        whole = target == "desktop"
        prompt = QMessageBox(self)
        prompt.setWindowTitle("Start sharing with Google?")
        scope = ("Send the entire desktop on ALL displays to Gemini until stopped? Other apps, notifications, "
                 "private information and annotations may be visible, even when switching windows."
                 if whole else "Send the selected window to Gemini while it is in front? All tabs and private "
                 "content in that window may be visible.")
        prompt.setText(scope + " Your questions go to Google. Audio is transcribed locally. API charges may apply.")
        auto = QCheckBox("Hands-free conversation • listen and send transcripts without review until stopped")
        prompt.setCheckBox(auto)
        prompt.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        prompt.setDefaultButton(QMessageBox.No)
        if prompt.exec() != QMessageBox.Yes:
            return
        self.hands_free = self.listen_next = auto.isChecked()
        self.dashboard.hide()
        self.hide()
        self.floating.mode(False, False)
        self.live_id += 1
        token = self.live_id
        self.live = windows_screen.WindowLive(key, self.engine.backend, target,
                                             lambda k, v: self.events.put(("live", (k, v), token)), self.cfg.live_model)
        self.share.setText(" Stop sharing")
        self.source.setCurrentText("Gemini")
        self.source.setEnabled(False)
        self.connection.setText("Gemini Live")
        self.live_audio()
        self.live.start()
        self.indicators()
        self.respond("Gemini Live", "Connecting to share all displays. Use Stop to end the session." if whole else
                     "Bring the selected window to the front, then return here to ask about it.")
        try:
            win32gui.SetForegroundWindow(target[0])
        except win32gui.error:
            pass

    def live_audio(self):
        if self.live:
            from prontus.live import Speaker

            try:
                self.live.voice(Speaker() if self.cfg.speak else None)
            except Exception:
                self.status.setText("Audio unavailable. Live replies will appear as text.")

    def end_live(self, why="Sharing stopped"):
        self.hands_free = self.listen_next = False
        self.session += 1
        self.silence()
        self.state()
        session, self.live = self.live, None
        self.live_id += 1
        if session:
            session.stop()
        self.share.setText(" Share screen")
        self.source.setEnabled(True)
        self.source.setCurrentIndex(0)
        self.record_ui()
        self.status.setText(why)
        self.indicators()

    def live_update(self, kind, value):
        if kind == "off":
            self.end_live(value or "Sharing stopped")
        elif kind in {"said", "told"}:
            self.respond("Gemini Live", value)
            if kind == "told":
                self.listen_next = self.hands_free
        elif kind == "on":
            self.status.setText("Connected. Ctrl + Alt + . stops sharing.")

    def try_gemini(self):
        if self.busy or self.live or self.listening or not self.entry.text().strip():
            return
        if QMessageBox.question(self, "Send to Gemini?",
                                "Send this question to Google instead of OpenAI? API charges may apply.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.source.setCurrentText("Gemini")
            self.submit()

    def ask_cloud(self, request):
        self.fallback.hide()
        if self.live:
            try:
                self.live.send_question(request)
                self.entry.clear()
                elapsed = round(time.monotonic() - self.live.last_frame)
                self.respond("Gemini Live", f"Asking about the last shared frame ({elapsed}s ago)…")
            except Exception as exc:
                self.status.setText(str(exc))
            return
        provider = self.source.currentText()
        key = windows_keys.read(provider)
        if not key:
            self.providers()
            return
        self.session += 1
        token = self.session
        self.busy = True
        self.source.setEnabled(False)
        self.state("Working", "Asking " + provider)
        self.respond(provider, "Waiting for an answer…")

        def work():
            try:
                answer = windows_ai.answer(provider, key, request)
                result = True, answer, request, False
            except windows_ai.Unavailable as exc:
                result = False, str(exc), request, provider == "OpenAI"
            except Exception as exc:
                result = False, str(exc), request, False
            self.events.put(("answer", result, token))

        threading.Thread(target=work, daemon=True).start()

"""The shared Prontus dashboard hosted in an isolated local Qt page."""
from __future__ import annotations

import html
import json
import os
import platform
import re
import secrets
from importlib.resources import files
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

from prontus import desk, shapes
from prontus.windows_shell import shortcut


def at_login():
    return (Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup/Prontus.lnk").is_file()


class WindowsDesk(desk.Desk):
    def _ready(self):
        rows = super()._ready()
        for row in rows:
            row["why"] = row["why"].replace("this Mac", "this PC")
            if row["id"] == "mine":
                row["ok"] = self.bar.owner.has_profile
                row["why"] = "Read eight sentences to learn your voice locally. Matching can make mistakes."
        return [r for r in rows if r["id"] not in {"access", "screen", "mic"}]

    def do_state(self):
        data = super().do_state()
        data["questionProviders"] = ["Gemini", "OpenAI"]
        data["try"] = ["open Notepad", "open Calculator"]
        data["mac"]["facts"][:0] = [
            {"name": "Windows", "value": platform.version()},
            {"name": "Memory", "value": f"{desk._ram():.0f} GB"},
        ]
        return data

    def do_settings(self):
        data = super().do_settings()
        data["login"] = at_login()
        data["values"]["watch"] = bool(self.bar.reader)
        data["values"]["outlook"] = self.bar.engine.backend.diary.outlook
        return data

    def do_set(self, name, value):
        if name == "login":
            shortcut(True, value is True)
        elif name == "outlook":
            self.bar.engine.backend.diary.outlook = value is True
        elif name == "watch":
            if bool(self.bar.reader) != (value is True):
                self.bar.memory()
        else:
            return super().do_set(name, value)
        return self.do_settings()

    def _thinker(self):
        if self._cfg.planner == "none":
            return "Built-in commands"
        return super()._thinker()

    def do_question(self, provider, text):
        """Stage text for review. Only the native Ask button or Enter sends it."""
        bar = self.bar
        if provider not in ("OpenAI", "Gemini") or not isinstance(text, str) or len(text) > 4000:
            raise ValueError("Check the provider and keep the question under 4,000 characters.")
        if bar.busy or bar.live or bar.listening or bar.loading or bar.enrolling:
            raise ValueError("Finish the current session before switching to a question.")
        if bar.entry.text().strip() and text.strip() and bar.entry.text() != text:
            raise ValueError("Finish or clear the draft in Controls first.")
        bar.source.setCurrentText(provider)
        if text.strip():
            bar.entry.setText(text)
        self.do_controls()
        bar.status.setText(f"Review the question. Press Ask to send this text to {provider}.")

    def do_controls(self):
        self.bar.dashboard.hide()
        self.bar.reveal()

    def do_draw(self):
        self.bar.draw()

    def do_share(self):
        self.bar.sharing()

    def do_keys(self):
        self.bar.providers()

    def do_permission(self, which):
        if which == "mic":
            os.startfile("ms-settings:privacy-microphone")  # noqa: S606

    def do_models(self):
        data = super().do_models()
        data["commandsOnly"] = self._cfg.planner == "none"
        for row in data["local"]:
            row["fit"] = row["fit"].replace("this Mac", "this PC")
        return data

    def do_apps(self):
        data = super().do_apps()
        data["connect"] = []
        return data


def page(name):
    nonce = secrets.token_hex(24)
    policy = (f"default-src 'none'; img-src data:; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; "
              "form-action 'none'; base-uri 'none'")
    source = files("prontus").joinpath("window.html").read_text(encoding="utf-8")
    source = re.sub(r"\bMac\b", "PC", source).replace("macOS", "Windows").replace("open Notes", "open Notepad")
    source = re.sub(r'^ +(?:sw|pick)\("(live_always|live_view|online_ear)",.*\n', "", source, flags=re.M)
    source = re.sub(r'^ +el\("h2", \{\}, "Let your AI apps.*\n', "", source, flags=re.M)
    source = source.replace('sw("careful", "Ignore other people talking", "Off: acts on everything it hears. '
                            'On: only on its name and clear commands"), ', "")
    source = source.replace("Shortcuts, Siri and scripts", "local scripts (review before running)")
    source = source.replace("Keychain", "Credential Manager")
    source = source.replace("Use Apple Mail for email", "Use Outlook for email")
    source = source.replace("Open Notes", "Open Notepad").replace("and then open Mail", "and then open Calculator")
    source = source.replace(", and learns each one's menus and shortcuts the first time you open it",
                            " with built-in launch support")
    source = source.replace("window.webkit?.messageHandlers?.desk?.postMessage(text);", 'window.prompt("desk", text);')
    source = source.replace("@media (prefers-color-scheme:dark)", "@media all")
    source = source.replace("</style>", """
:root,html,body{color-scheme:dark}
body.plain{background:#2c3233;color-scheme:dark}main{background:#181c1d}
select,select.box,option,optgroup{background-color:#262b2c;color:#eef3f2}
select.box option:checked{background-color:#0e9995;color:#ffffff}
input::placeholder{color:#91a39f}button:focus-visible{outline:2px solid var(--go)}
@media(prefers-reduced-motion:no-preference){main>*{animation:arrive .16s ease-out}
@keyframes arrive{from{opacity:.3;transform:translateY(3px)}}}
</style>""")
    source = source.replace('el("h2", {}, "General"),', """
        el("div.pair", {}, btn("Controls",()=>call("controls")),btn("API keys",()=>call("keys")),
          btn("Microphone access",()=>call("permission",{which:"mic"}))),
        el("div.pair", {}, btn("Draw on screen",()=>call("draw")), btn("Share screen",()=>call("share"))),
        el("h2", {}, "General"),""")
    source = source.replace('sw("login", "Start when you log in")', """
        sw("outlook", "Use classic Outlook this session", "Read your default calendar and save new appointments there. "
            + "Your account may sync them. Local timers and reminders stay on this PC."),
        sw("login", "Start when you log in")""")
    source = source.replace('s.disk < 10 ?', """
        el("div.pair", {}, btn("API keys",()=>call("keys")),btn("Ask OpenAI or Gemini",()=>call("controls"))),
        s.disk < 10 ?""")
    return (source.replace("{{nonce}}", nonce).replace("{{policy}}", policy).replace("{{glass}}", "false")
            .replace("{{logo}}", json.dumps(shapes.for_window())).replace("{{name}}", html.escape(name)))


class LocalPage(QWebEnginePage):
    request = Signal(str)

    def acceptNavigationRequest(self, url, kind, main):
        if main and url.scheme() == "data" and not getattr(self, "_loaded", False):
            self._loaded = True
            return True
        return False

    def javaScriptPrompt(self, origin, message, default):
        if message != "desk" or len(default) > 32000:
            return False, ""
        self.request.emit(default)
        return True, ""


class Dashboard(QWebEngineView):
    notify = Signal(dict)

    def __init__(self, bar):
        super().__init__()
        self.setWindowIcon(bar.windowIcon())
        self.setWindowTitle(bar.cfg.name)
        self.resize(940, 660)
        self.setMinimumSize(740, 480)
        self.setContextMenuPolicy(Qt.NoContextMenu)
        self.setAcceptDrops(False)
        self.profile = QWebEngineProfile(self)
        local = LocalPage(self.profile, self)
        self.setPage(local)
        for option in ("LocalContentCanAccessFileUrls", "LocalContentCanAccessRemoteUrls", "JavascriptCanOpenWindows"):
            self.settings().setAttribute(getattr(QWebEngineSettings.WebAttribute, option), False)
        self.desk = WindowsDesk(bar, self.notify.emit)
        local.request.connect(self.receive, Qt.QueuedConnection)
        self.notify.connect(self.tell)
        self.setHtml(page(bar.cfg.name))

    def receive(self, raw):
        message = json.loads(raw)
        if not isinstance(message, dict) or "id" not in message:
            return
        try:
            data = self.desk.call(message["do"], message.get("args", {}))
        except Exception as exc:
            data = {"error": f"Could not complete this request ({type(exc).__name__})."}
        self.tell({"reply": message["id"], "data": data})

    def tell(self, event):
        self.page().runJavaScript("window.fromApp?.(" + json.dumps(json.dumps(event)) + ")")

    def open_home(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        QTimer.singleShot(0, lambda: self.tell({"open": "home"}))

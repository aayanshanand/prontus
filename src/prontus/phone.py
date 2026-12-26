"""Use this Mac from a phone: a small web page to ask, watch, approve and stop.

The server listens on this Mac only. Tailscale carries it to the owner's own devices over HTTPS, so it is never open to the
Wi-Fi or the internet. Every call also needs the pairing key, which travels in a header and never in an address.
"""

from __future__ import annotations

import hmac
import json
import os
import queue
import secrets
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from prontus.engine import Engine
from prontus.types import Step

PORT = 8787
ANSWER_SECONDS = 60
HEADERS = {
    "cache-control": "no-store", "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer", "x-frame-options": "DENY",
    "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                               "connect-src 'self'; img-src 'self'; "
                               "base-uri 'none'; form-action 'none'",
}


def pairing_key(home: Path, renew: bool = False) -> str:
    path = home / "phone.key"
    if renew or not path.exists():
        home.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32))
    return path.read_text().strip()


class Remote:
    """What the phone sees. One worker runs requests in turn; a new request replaces the running one."""

    def __init__(self, engine: Engine):
        self.engine = engine
        engine.emit, engine.confirm = self._on_event, self._confirm
        self._change = threading.Condition()
        self._turn = 0
        self._lines: list[dict] = []
        self._question: dict | None = None
        self._answer: bool | None = None
        self._jobs: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._work, daemon=True, name="phone-worker").start()

    def state(self, since: int, wait: float = 25) -> dict:
        """Returns at once if something is new, else when something happens."""
        with self._change:
            self._change.wait_for(lambda: self._turn != since, wait)
            return {"name": self.engine.name, "turn": self._turn,
                    "busy": self.engine.running, "lines": self._lines[-40:], "question": self._question}

    def ask(self, text: str) -> None:
        self.stop()
        self._say("you", text)
        self._jobs.put(text)

    def stop(self) -> None:
        while not self._jobs.empty():
            try:
                self._jobs.get_nowait()
            except queue.Empty:
                break
        self.engine.stop()
        with self._change:
            self._answer = False if self._question else self._answer
            self._change.notify_all()

    def answer(self, number: str, yes: bool) -> bool:
        with self._change:
            if not self._question or self._question["id"] != number:
                return False  # an old question must never approve a new step
            self._answer = yes
            self._change.notify_all()
            return True

    def _confirm(self, reason: str, step: Step) -> bool:
        with self._change:
            self._question = {"id": secrets.token_hex(8), "what": step.describe(), "why": reason}
            self._answer = None
            self._turn += 1
            self._change.notify_all()
            self._change.wait_for(lambda: self._answer is not None, ANSWER_SECONDS)
            yes, self._question, self._answer = self._answer is True, None, None
            self._turn += 1
            self._change.notify_all()
            return yes

    def _say(self, who: str, text: str) -> None:
        with self._change:
            self._lines.append({"who": who, "text": text[:2000]})
            del self._lines[:-80]
            self._turn += 1
            self._change.notify_all()

    def _on_event(self, kind: str, text: str) -> None:
        if kind == "step":
            self._say("step", text)
        elif kind == "thinking":  # nothing to write, but the phone should show that work has started
            with self._change:
                self._turn += 1
                self._change.notify_all()

    def _work(self) -> None:
        while True:
            text = self._jobs.get()
            try:
                result = self.engine.run(text)
                self._say("mac" if result.ok else "problem", result.message or ("Done." if result.ok else "Stopped."))
            except Exception as e:  # one bad request must not end the session
                self._say("problem", f"Something went wrong: {type(e).__name__}: {e}")


def make_server(remote: Remote, key: str, port: int = PORT) -> ThreadingHTTPServer:
    icon = files("prontus.app").joinpath("icon.png").read_bytes()
    page = files("prontus").joinpath("phone.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 40

        def _reply(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            for name, value in HEADERS.items():
                self.send_header(name, value)
            self.send_header("content-type", kind)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: object, code: int = 200) -> None:
            self._reply(code, json.dumps(data, ensure_ascii=False).encode())

        def _paired(self) -> bool:
            given = self.headers.get("authorization", "").removeprefix("Bearer ").encode()
            if hmac.compare_digest(given, key.encode()):
                return True
            self.close_connection = True
            self._json({"error": "not paired"}, 401)
            return False

        def do_GET(self) -> None:
            path, _, query = self.path.partition("?")
            if path == "/icon.png":
                self._reply(200, icon, "image/png")
            elif path == "/":
                self._reply(200, page, "text/html; charset=utf-8")
            elif path == "/api/state":
                if self._paired():
                    since = query.removeprefix("since=")
                    self._json(remote.state(int(since) if since.isdigit() else -1))
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self) -> None:
            if not self._paired():
                return
            size = self.headers.get("content-length", "")
            if not size.isdigit() or int(size) > 8192:
                self.close_connection = True
                self._json({"error": "too long"}, 413)
                return
            try:
                body = json.loads(self.rfile.read(int(size)) or b"{}")
            except ValueError:
                body = None
            if not isinstance(body, dict):
                self._json({"error": "bad request"}, 400)
            elif self.path == "/api/ask" and isinstance(body.get("text"), str) and body["text"].strip():
                remote.ask(body["text"].strip()[:2000])
                self._json({"ok": True})
            elif self.path == "/api/stop":
                remote.stop()
                self._json({"ok": True})
            elif self.path == "/api/answer":
                self._json({"ok": remote.answer(str(body.get("id")), body.get("yes") is True)})
            else:
                self._json({"error": "bad request"}, 400)

        def log_message(self, *args) -> None:  # requests stay out of the terminal
            return

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


def tailscale_host() -> str | None:
    """This Mac's private Tailscale name, if Tailscale is on."""
    binary = shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    try:
        out = subprocess.run([binary, "status", "--json"], capture_output=True, timeout=5, check=True).stdout
        info = json.loads(out)
        return info["Self"]["DNSName"].rstrip(".") if info.get("BackendState") == "Running" else None
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return None


def serve(engine: Engine, home: Path, port: int = PORT, renew: bool = False) -> None:
    key = pairing_key(home, renew)
    server = make_server(Remote(engine), key, port)
    host = tailscale_host()
    if host:
        link = f"https://{host}/#{key}"
        print(f"Once only, in another terminal window:\n  tailscale serve --bg {port}\n")
        print(f"Then open this on your phone, with Tailscale on. It is a key to this Mac, so do not share it:\n  {link}\n")
        try:
            import segno

            segno.make(link).terminal(compact=True)
        except ImportError:
            pass
    else:
        print("Your phone needs a private way to reach this Mac. Install Tailscale (free) on both, sign in with the same\n"
              "account, then run this again: https://tailscale.com/download")
        print(f"\nTo try the page on this Mac: http://127.0.0.1:{port}/#{key}")
    print("\nKeep this window open. The Mac must be awake and unlocked. Control-C ends it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        engine.stop()
        time.sleep(0.1)

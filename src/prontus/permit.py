# ruff: noqa: E501
"""The permission to see the screen, and why it can look switched on and do nothing.

macOS ties it to one exact build of the app. After the app was built again, the list in System Settings still shows the old entry, switched on,
while the new app may see nothing and is asked for again and again. macOS also tells a running app only once, when it starts. So: ask a new
process what is true now, throw away our own stale entry, let macOS list the app that is really here, and start again once it is allowed."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from AppKit import NSApplication
from PyObjCTools import AppHelper

from prontus import app
from prontus.backends.mac import can_see_screen
from prontus.power import reopen

PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"
_ASK = "import Quartz as q; print(int(bool(q.CGPreflightScreenCaptureAccess(){})))"


def now(ask: bool = False) -> bool:
    """What macOS says to a process that starts at this moment. It counts as part of this app."""
    code = _ASK.format(" or q.CGRequestScreenCaptureAccess()" if ask else "")
    try:
        out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.strip().endswith("1")


class Permit:
    def __init__(self, bar):
        self.bar, self._note, self._busy = bar, bar.cfg.home / "after.json", threading.Lock()
        print(f"May see the screen: {'yes' if can_see_screen() else 'no'}.", flush=True)
        self._again = False  # we already started again for this, so doing it once more would go round in circles

    def resumed(self) -> bool:
        """Called at the start: whether sharing should go on, because it was asked for before we had to start again."""
        try:
            said = json.loads(self._note.read_text())
            self._note.unlink()
        except (OSError, ValueError):
            return False
        self._again = time.time() - said.get("at", 0) < 180
        print(f"Started again for the screen permission: {'allowed' if can_see_screen() else 'still not allowed'}.", flush=True)
        return self._again and bool(said.get("share"))

    def ensure(self, share: bool = False) -> bool:
        """True if the screen can be seen. Otherwise it puts things right, and comes back to the sharing after a new start. Takes minutes, so
        it belongs on a thread of its own."""
        if can_see_screen():
            return True
        if not self._busy.acquire(blocking=False):
            return False
        try:
            if now():
                self._start_again(share)
                return False
            if app.APP.exists():
                subprocess.run(["/usr/bin/tccutil", "reset", "ScreenCapture", app.ID], capture_output=True, check=False)
            print("The screen permission was missing or belonged to an older build, so it was asked for anew.", flush=True)
            now(ask=True)
            subprocess.run(["/usr/bin/open", PANE], check=False)
            self._tell("Switch on Prontus in this list, even if it was on before: macOS had it for an older version of me. "
                       "I notice it, start again by myself and go on. If macOS then asks about the private window picker, choose Allow")
            for _ in range(80):
                time.sleep(3)
                if now():
                    self._start_again(share)
                    return False
            return False
        finally:
            self._busy.release()

    def _tell(self, text: str) -> None:
        AppHelper.callAfter(self.bar.status.setStringValue_, text)
        AppHelper.callAfter(self.bar._reply, text, False)

    def _start_again(self, share: bool) -> None:
        if self._again or not app.APP.exists():
            self._tell("macOS says I am allowed but shows me nothing. Remove Prontus from the list with the minus sign, add it again with plus, and open it anew")
            return
        self._note.write_text(json.dumps({"share": share, "at": time.time()}))
        if self.bar._listener is not None and self.bar._listener.listening:
            Path(self.bar.cfg.home / "listening").touch()
        reopen(app.APP)
        AppHelper.callAfter(NSApplication.sharedApplication().terminate_, None)

# ruff: noqa: E501
"""The live mode as the owner meets it: asking once, the small sign at the top of the screen, the microphone, and the way out."""

from __future__ import annotations

import json
import re
import threading
import time

from AppKit import NSColor, NSFont, NSMakeRect, NSScreen, NSTextField
from PyObjCTools import AppHelper

from prontus import live, look, models
from prontus.backends.mac import can_see_screen, locked
from prontus.careful import FEW
from prontus.hands import Hands
from prontus.intent import ends_share, is_no, is_stop, is_yes, wants_share
from prontus.listen import Desk

HIGH, WIDE = 38, 300


class Sign:
    """Says for as long as it lasts that the screen is shared, which app is seen, and ends it with one click."""

    def __init__(self, panel, target):
        self.panel, glass = panel, look.glass(WIDE, HIGH, HIGH / 2)
        panel.setContentView_(glass)
        self._dot = look.Quartz.CALayer.layer()
        self._dot.setFrame_(((17, HIGH / 2 - 4), (8, 8)))
        self._dot.setCornerRadius_(4)
        self._dot.setBackgroundColor_(look.color(look.ACCENT).CGColor())
        glass.layer().addSublayer_(self._dot)
        self.text = NSTextField.labelWithString_("")
        self.text.setFont_(NSFont.systemFontOfSize_(13))
        self.text.setTextColor_(NSColor.whiteColor())
        self.text.setLineBreakMode_(4)
        self.text.setFrame_(NSMakeRect(34, 10, WIDE - 34 - 66, 18))
        glass.addSubview_(self.text)
        look.button(glass, "Stop", "Stop sharing", WIDE - 62, 4, 54, target, "share:")

    def show(self, words: str) -> None:
        self.text.setStringValue_(words)
        if self.panel.isVisible():
            return
        space = NSScreen.mainScreen().visibleFrame()
        self.panel.setFrame_display_(NSMakeRect(space.origin.x + (space.size.width - WIDE) / 2, space.origin.y + space.size.height - HIGH - 10, WIDE, HIGH), True)
        look.appear(self.panel)
        self.panel.orderFrontRegardless()
        if not look.still():
            beat = look.Quartz.CABasicAnimation.animationWithKeyPath_("opacity")
            beat.setFromValue_(1.0)
            beat.setToValue_(0.35)
            beat.setDuration_(1.1)
            beat.setAutoreverses_(True)
            beat.setRepeatCount_(1e9)
            self._dot.addAnimation_forKey_(beat, "beat")

    def hide(self) -> None:
        self._dot.removeAllAnimations()
        self.panel.orderOut_(None)


class Sharing:
    def __init__(self, bar):
        self.bar, self._live, self._sign, self._starting, self._app = bar, None, None, False, ""
        self._opened = False  # the microphone was off before
        self._quietly = False  # it began by itself, so nobody needs to be told
        self._failed = 0
        self._mine = False    # the end was wanted
        self._whole = False   # the whole screen rather than the window in front
        self.asking = False   # the question before the first time is open

    @property
    def on(self) -> bool:
        return self._live is not None or self._starting

    @property
    def live(self) -> bool:
        return self._live is not None and self._live.on

    def toggle(self) -> None:
        self.stop() if self.on else self.start()

    def answered(self, text: str) -> None:
        """What was said while the question stood there. Only a yes or a no counts: anything else is talk in the room."""
        words = text.lower().strip(" .!?")
        if is_no(text) or is_stop(text) or ends_share(text) or re.search(r"\bnot now\b|\bmat\b|\bnahi+n?\b|\bcancel\b|\bdon'?t\b", words):
            self.bar._words.put("Not now")
        elif is_yes(text) or wants_share(text) or re.fullmatch(r"(?:(?:yes|yeah|yep|haan|ha|han|ok|okay|sure|please|theek hai|go ahead|start|share|begin|do|kar|karo|do it|it|now|shuru|chalu|ji)[\s,]*){1,6}", words):
            self.bar._words.put("Share")

    def glimpse(self) -> None:
        if self.live:
            self._live.glimpse()

    def voice(self, on: bool) -> None:
        """Replies aloud, or written only, which is how it begins."""
        if self._live is not None and (self._live._speaker is not None) != on:
            self._live.voice(live.Speaker() if on else None)

    def _said(self) -> dict:
        try:
            said = json.loads((self.bar.cfg.home / "live.json").read_text())
            return said if isinstance(said, dict) else {}
        except (OSError, ValueError):
            return {}

    def _hold(self, on: bool) -> None:
        """They said stop, so it stays off, also after a new start, until they ask for it again."""
        if (said := self._said()).get("agreed"):
            (self.bar.cfg.home / "live.json").write_text(json.dumps({**said, "held": on}))

    def keep(self) -> None:
        """Always on: begins again by itself after a start, an unlocking or a lost line, unless they stopped it."""
        said = self._said()
        if self.bar.cfg.live_always and not self.on and not self.bar.cfg.offline and said.get("agreed") and not said.get("held") and can_see_screen() and not locked():
            self.start(by_itself=True)

    def _again(self, why: str) -> None:
        """The line was lost or the free minutes are over. Meanwhile the ears on this Mac do the work alone."""
        self._failed += 1
        wait = 900 if "used up" in why else min(600, 4 * 3 ** min(self._failed, 5))
        AppHelper.callAfter(AppHelper.callLater, wait, self.keep)

    def start(self, whole: bool = False, by_itself: bool = False) -> None:
        self._quietly = by_itself
        if not by_itself:
            self._hold(False)
        self._whole = whole or self.bar.cfg.live_view == "screen"
        if self._live is None and self.bar._listener is not None and not self.asking:
            print("Asked to share the screen.", flush=True)
        if not self.on:
            self._starting = True
            threading.Thread(target=self._begin, daemon=True, name="share").start()

    def stop(self, why: str = "Stopped sharing", hold: bool = True) -> None:
        self._starting, self._mine = False, True
        if hold:
            self._hold(True)
        if self._live is not None:
            self._live.stop(why)

    def hush(self) -> None:
        if self._live is not None:
            self._live.hush()

    def _tell(self, text: str, loud: bool = False) -> None:
        """`loud` is for what the owner has to know: the small icon has no line of text, so it gets a bubble."""
        AppHelper.callAfter(self.bar.status.setStringValue_, text)
        if loud:
            print(f"Sharing: {text}", flush=True)
            AppHelper.callAfter(self.bar._reply, text, False)

    def _refused(self) -> str:
        """Why it cannot be, in words the owner can do something with."""
        cfg = self.bar.cfg
        if cfg.offline:
            return "Sharing needs the internet, and I am set to stay offline. Change that under Settings first"
        if locked():
            return "The Mac is locked"
        return ""

    def _agreed(self) -> bool:
        """Asked once. What goes to Google here is more than the words of a request, so it is said before anything is sent."""
        note = self.bar.cfg.home / "live.json"
        try:
            if json.loads(note.read_text()).get("agreed"):
                return True
        except (OSError, ValueError, AttributeError):
            pass
        self.asking = True
        try:
            answer = self.bar._ask_words(live.NOTICE, ["Share", "Not now"], 180)
        finally:
            self.asking = False
        if (answer or "").strip().lower() != "share":
            return False
        note.write_text(json.dumps({"agreed": time.strftime("%Y-%m-%d")}))
        return True

    def _begin(self) -> None:
        try:
            if why := self._refused():
                self._tell(why, True)
                return
            if not self.bar.permit.ensure(share=True):
                return
            key = models.read_key("gemini")
            if not key:
                self._tell("Sharing needs a free Gemini key. Add it under Models", True)
                AppHelper.callAfter(self.bar.open_window, "models")
                return
            if not self._agreed():
                self._tell("Not shared. Say “share my screen” whenever you like", True)
                return
            ear = self._microphone()
            if ear is None:
                self._tell("I need the microphone for this. Open the window and choose Voice", True)
                return
            if not self._starting:
                return
            self._tell("Connecting…")
            AppHelper.callAfter(self._show, None)
            engine, name = self.bar.engine, self.bar.engine.name
            words = tuple(dict.fromkeys([name, *FEW, *[a for a in engine.backend.apps() if len(a) < 22][:60]]))
            self._live = live.Live(key, lambda: engine.backend.view(self._whole), Hands(engine), self._hears, live.Speaker() if self.bar._speak else None, name=name, words=words, wishes=engine.me.wants, always=self.bar.cfg.live_always,
                                   echo=not ear.clear, models=tuple(dict.fromkeys([self.bar.cfg.live_model, *live.MODELS])))
            ear.tap = self._piece
            self._live.start()
        except Exception as e:
            self._live = None
            AppHelper.callAfter(self._hide)
            self._tell(f"Sharing could not start: {type(e).__name__}: {e}", True)
        finally:
            self._starting = False

    def _microphone(self):
        """The bar's own microphone, switched on if it is off."""
        self._opened = self.bar._listener is None or not self.bar._listener.listening
        if self._opened:
            AppHelper.callAfter(self.bar.toggle_mic)
        end = time.monotonic() + 45
        while time.monotonic() < end:
            if self.bar._listener is not None and self.bar._listener.listening:
                return self.bar._listener
            if not self._starting:
                return None
            time.sleep(0.1)
        return None

    def _piece(self, piece) -> bool:
        """True if this sound went to the live model. While a question is open the ear on this Mac listens for the answer instead: a yes to
        "send it?" is heard here, and never by way of the model that wants to send it."""
        if self._live is None or not self._live.on:
            return False
        if self.bar.engine.asking or self.bar._words is not None or self.bar.whose.lessons is not None:  # or it would act on the practice sentences
            self._live.hear(piece * 0)
            return False
        self._live.hear(piece)
        return False  # the ears on this Mac listen as well: a plain command is quicker without a detour

    def at_once(self, request: str) -> bool:
        """A plain command while sharing: done here in a moment, and the live model is told so when it wants to do the same."""
        if self._live is None or not self._live.on:
            return False
        self._live.done = (time.monotonic(), request)
        return True

    def took(self, words: str, at: float = 0.0) -> None:
        """This is being done on this Mac. The live model hears it too, and must not do it a second time."""
        if self._live is not None:
            self._live.taken = (at or time.monotonic(), words)

    def missed(self, since: float) -> bool:
        """Whether nothing came back from the other end since then, though somebody spoke."""
        return self._live is None or not self._live.on or self._live.answered < since

    def _hears(self, kind: str, text: str) -> None:
        bar = self.bar
        match kind:
            case "on":
                AppHelper.callAfter(self._show, self._app)
                AppHelper.callAfter(bar._mood, "listening")
                self._tell("I see and hear you. Say “stop sharing” to end", not self._quietly)
                self._failed, self._mine = 0, False
                print(f"Sharing with {text}.", flush=True)
            case "app":
                self._app = text
                AppHelper.callAfter(self._show, text)
            case "heard":
                AppHelper.callAfter(bar._show_heard, text)
                if is_stop(text) and len(text.split()) < 4:
                    bar.engine.stop()
            case "said":
                AppHelper.callAfter(bar._mood, "working")
                AppHelper.callAfter(bar._say_live, text)
            case "told" if self._live is not None and self._live._speaker is None or len(text) > 90:
                AppHelper.callAfter(bar._reply, text, False)  # it was not heard, so it stays there to be read
                AppHelper.callAfter(bar._mood, "listening")
            case "told":
                AppHelper.callAfter(bar._mood, "listening")
            case "doing":
                AppHelper.callAfter(bar._mood, "working")
                self._tell(text)
            case "off":
                self._live = None
                if bar._listener is not None:
                    bar._listener.tap = None
                bar._ear = Desk()
                AppHelper.callAfter(self._hide)
                wanted = self._mine or text == "Stopped sharing"
                if text == "Stopped sharing":
                    self._hold(True)
                self._mine = False
                if bar.cfg.live_always and not wanted:
                    self._again(text)
                if self._opened and wanted and not bar.cfg.live_always and bar._listener is not None and bar._listener.listening:
                    AppHelper.callAfter(bar.toggle_mic)  # as it was before
                AppHelper.callAfter(bar._mood)
                self._tell(text or "Stopped sharing", wanted or not bar.cfg.live_always or "used up" in text)

    def _show(self, app: str | None) -> None:
        """None while it connects."""
        if self._live is None and not self._starting:
            return
        if self._sign is None:
            self._sign = Sign(self.bar._floating(NSMakeRect(0, 0, WIDE, HIGH), clicks=True), self.bar._delegate)
        self._sign.show("Connecting…" if app is None else f"Sharing {app}" if app else "Sharing, nothing to see here")

    def rehearse(self) -> dict:
        """Everything but the network, for five seconds. What would be sent is counted and thrown away."""
        if self.on:
            return {"ok": False, "message": "The screen is being shared"}
        sent: dict[str, int] = {"audio": 0, "video": 0}

        class Nowhere:
            waiting = 0

            def __init__(self, url, on_text, on_closed):
                self._say, self._over = on_text, on_closed

            def send(self, text: str) -> None:
                message = json.loads(text)
                if "setup" in message:
                    self._say('{"setupComplete": {}}')
                for kind in (message.get("realtimeInput") or {}):
                    sent[kind] = sent.get(kind, 0) + 1

            def close(self, code: int = 1000) -> None:
                self._over(live.Closed(code))

        self._starting, seen, ear = True, "", None
        try:
            why = "" if can_see_screen() else "it may not see the screen"
            ear = self._microphone()
            if ear is None:
                return {"ok": False, "message": "no microphone"}
            speaker = live.Speaker()
            self._quietly = True
            self._live = live.Live("", self.bar.engine.backend.view, Hands(self.bar.engine), self._hears, speaker, url="", connect=Nowhere, echo=not ear.clear)
            AppHelper.callAfter(self._show, None)
            ear.tap = self._piece
            self._live.start()
            for _ in range(50):
                time.sleep(0.1)
                seen = self._app or seen
            shown = self._sign is not None and bool(self._sign.panel.isVisible())
            self._live.stop("That was only a test")
        except Exception as e:
            self._live = None
            if ear is not None:
                ear.tap = None
            AppHelper.callAfter(self._hide)
            return {"ok": False, "message": f"{type(e).__name__}: {e}"}
        finally:
            self._starting = False
        good = sent["audio"] > 20 and sent["video"] > 0 and shown
        return {"ok": good, "message": f"saw {seen or 'nothing'}, {sent['video']} pictures, {sent['audio'] / 10:.1f} s of sound, sign {'shown' if shown else 'missing'}"
                                       f"{', microphone leaves out the Mac' if ear.clear else ', plain microphone'}{', ' + why if why else ''}"}

    def _hide(self) -> None:
        if self._sign is not None:
            self._sign.hide()

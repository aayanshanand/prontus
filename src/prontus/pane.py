"""A card on the screen: a pane of glass with a small page in it (see cards.py for what can be on one)."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable
from importlib.resources import files

import objc
from AppKit import NSApplication, NSMakeRect
from Foundation import NSObject
from PyObjCTools import AppHelper
from WebKit import WKWebView, WKWebViewConfiguration

from prontus import look

WIDTH, MOST = 440.0, 620.0


def page() -> str:
    nonce = secrets.token_urlsafe(16)
    policy = f"default-src 'none'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; form-action 'none'; base-uri 'none'"
    text = files("prontus").joinpath("card.html").read_text(encoding="utf-8")
    return text.replace("{{policy}}", policy).replace("{{nonce}}", nonce)


class CardWeb(WKWebView):
    def acceptsFirstMouse_(self, event):
        return True  # one click is enough, although we are never the app in front


class CardBridge(NSObject):
    def initWithPane_(self, pane):
        self = objc.super(CardBridge, self).init()
        if self is not None:
            self.pane = pane
        return self

    def userContentController_didReceiveScriptMessage_(self, controller, message):
        try:
            data = json.loads(str(message.body()))
            self.pane.received(str(data["act"]), int(data.get("n") or 0))
        except Exception as e:  # an error in here would end the app
            print(f"Card: {type(e).__name__}: {e}")


class Pane:
    """`panel` is an empty floating window, `place` says where one of a given height goes, `act` hears what was pressed."""

    def __init__(self, panel, place: Callable[[float], object], act: Callable[[dict, str, int], None]):
        self.panel, self._place, self._act = panel, place, act
        self.card: dict | None = None
        self.pinned, self._ready, self._turn, self._shown = False, False, None, False
        self._glass = look.glass(WIDTH, 120)
        panel.setContentView_(self._glass)
        self._bridge = CardBridge.alloc().initWithPane_(self)
        settings = WKWebViewConfiguration.alloc().init()
        settings.userContentController().addScriptMessageHandler_name_(self._bridge, "card")
        self._web = CardWeb.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, WIDTH, 120), settings)
        self._web.setAutoresizingMask_(18)
        self._web.setValue_forKey_(False, "drawsBackground")
        self._glass.addSubview_(self._web)
        self._web.loadHTMLString_baseURL_(page(), None)

    def show(self, card: dict, seconds: float | None) -> None:
        """For so many seconds, or until it is closed."""
        self.card, self._turn = card, object()
        if self._ready:
            self._draw()
        if seconds:
            turn = self._turn
            AppHelper.callLater(seconds, lambda: self.hide() if self._turn is turn and not self.pinned else None)

    def _draw(self) -> None:
        # As text inside a JSON string, so nothing in it can ever run as code.
        text = json.dumps(json.dumps(self.card))  # with every letter beyond ASCII written as a number
        text = text.replace("<", "\\u003c")
        self._web.evaluateJavaScript_completionHandler_(f"window.show({text})", None)

    def hide(self) -> None:
        self._turn, self._shown = object(), False
        self.panel.orderOut_(None)

    def received(self, act: str, n: int) -> None:
        if act == "ready":
            self._ready = True
            if self.card is not None:
                self._draw()
        elif act == "size":
            high = min(max(float(n), 60.0), MOST)
            if self._shown:  # it grows upwards from where it is
                now = self.panel.frame()
                self.panel.setFrame_display_(NSMakeRect(now.origin.x, now.origin.y, WIDTH, high), True)
            else:
                self.panel.setFrame_display_(self._place(high), True)
                look.appear(self.panel)
                self._shown = True
            self.panel.orderFrontRegardless()
        elif act == "drag":
            if (event := NSApplication.sharedApplication().currentEvent()) is not None:
                self.panel.performWindowDragWithEvent_(event)
        elif act == "pin":
            self.pinned = not self.pinned
        elif act == "close":
            self.pinned = False
            self.hide()
            self._act(self.card or {}, "close", 0)
        elif self.card is not None:
            self._act(self.card, act, n)

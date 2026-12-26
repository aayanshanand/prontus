"""Pictures of our own windows, for reviewing how they look and for bug reports: prontus picture. Nothing else on the screen
is in them, and because they are our own windows, no Screen Recording permission is needed."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path

from AppKit import NSBitmapImageFileTypePNG, NSBitmapImageRep
from PyObjCTools import AppHelper

from prontus.types import Step

PAGES = ("home", "history", "teach", "apps", "models", "settings", "setup")


def _main(action: Callable[[], object], seconds: float = 8) -> object:
    """Run on the main thread and wait for the answer."""
    box, done = [], threading.Event()

    def go() -> None:
        try:
            box.append(action())
        except Exception as e:
            box.append(e)
        done.set()

    AppHelper.callAfter(go)
    done.wait(seconds)
    if box and isinstance(box[0], Exception):
        raise box[0]
    return box[0] if box else None


def _save(rep, path: Path) -> bool:
    data = rep.representationUsingType_properties_(NSBitmapImageFileTypePNG, {}) if rep is not None else None
    return bool(data is not None and data.writeToFile_atomically_(str(path), True))


def view(it, path: Path) -> bool:
    def go() -> bool:
        box = it.bounds()
        rep = it.bitmapImageRepForCachingDisplayInRect_(box)
        it.cacheDisplayInRect_toBitmapImageRep_(box, rep)
        return _save(rep, path)

    return bool(_main(go))


def web(it, path: Path) -> bool:
    done, good = threading.Event(), []

    def got(image, error) -> None:
        try:
            good.append(image is not None and _save(NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation()), path))
        finally:
            done.set()

    _main(lambda: it.takeSnapshotWithConfiguration_completionHandler_(None, got))
    done.wait(8)
    return bool(good and good[0])


def tour(bar, folder: Path) -> dict:
    """Every page and every state, as files, with a list of what worked."""
    folder.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {}

    def take(name: str, how: Callable[[object, Path], bool], it) -> None:
        try:
            report[name] = how(it, folder / f"{name}.png")
        except Exception as e:
            report[name] = f"{type(e).__name__}: {e}"

    _main(lambda: bar.open_window("home"))
    for _ in range(50):
        if bar._window._ready:
            break
        time.sleep(0.1)
    for page in PAGES:
        _main(lambda page=page: bar._window.tell({"open": page}))
        time.sleep(1.2)
        take(f"window-{page}", web, bar._window._web)
    _main(lambda: bar._window._win.orderOut_(None))
    _main(bar._window.closed)
    _main(lambda: bar.show(keyboard=False))
    time.sleep(0.4)
    take("bar", view, bar.panel.contentView())
    for mood in ("thinking", "asking", "done"):
        _main(lambda mood=mood: bar._mood(mood))
        time.sleep(0.4)
        take(f"bar-{mood}", view, bar.panel.contentView())
    _main(lambda: bar._reply("Your bill is Rs 1,840, due on 28 December.\nBijli ka bill 28 tareekh tak bharna hai.", True))
    time.sleep(0.4)
    take("reply", view, bar.bubble.contentView())
    _main(lambda: bar._reply(""))
    _main(lambda: bar._show_card("return can send this: See you at 5", Step("press", keys="return")))
    time.sleep(0.4)
    take("question", view, bar.card.contentView())
    _main(lambda: bar.card.orderOut_(None))
    _main(bar._mood)
    _main(lambda: bar.resize("mini"))
    time.sleep(0.4)
    for mood in ("idle", "listening", "thinking", "working", "asking", "done", "stopped"):
        _main(lambda mood=mood: bar.orb_face.set(mood))
        time.sleep(0.7)
        take(f"icon-{mood}", view, bar.orb.contentView())
    _main(lambda: bar.orb_face.set("listening"))
    _main(bar.orb_face.hear)
    time.sleep(0.4)
    take("icon-hearing", view, bar.orb.contentView())
    _main(bar._mood)
    _main(lambda: bar.pointer.set("working"))
    _main(lambda: bar.pointer.fly(300, 300, ""))
    time.sleep(0.9)
    take("pointer", view, bar.pointer.panel.contentView())
    _main(lambda: bar.pointer.fly(900, 700, "click"))
    time.sleep(0.16)
    take("pointer-flying", view, bar.pointer.panel.contentView())
    time.sleep(0.6)
    _main(lambda: bar.pointer.set("done"))
    time.sleep(0.6)
    take("pointer-done", view, bar.pointer.panel.contentView())
    _main(lambda: bar.pointer.set("idle"))
    _main(lambda: bar.caption.heard("play some soothing music on YouTube", bar.orb.frame()))
    _main(lambda: bar.caption.doing("Click “Deep Relaxing Music”", bar.orb.frame()))
    time.sleep(0.5)
    take("caption", view, bar.caption.panel.contentView())
    _main(bar.caption.hide)
    _main(lambda: bar.marks.add(300, 500, 140, 32, "Open the layers first"))
    _main(lambda: bar.marks.add(560, 380, 60, 60, "Then click here to add the mask"))
    time.sleep(0.4)
    take("marks", view, bar.marks.panel.contentView())
    _main(bar.marks.clear)
    (folder / "report.json").write_text(json.dumps(report, indent=1))
    return report

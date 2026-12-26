"""Keeps answers quick on battery, and lets a new version start by itself.

macOS slows down apps without a window in front ("App Nap"), and does so more on battery. For something that listens, that means
words arrive late. So we say what we are doing, in Apple's own terms. On battery the model on this Mac also gets much slower,
and it eats the charge, so an online one is preferred if the owner allowed any.
"""

from __future__ import annotations

import ctypes
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

_known: tuple[float, bool] = (-1e9, False)
_AWAKE, _QUICK = 0x00EFFFFF, 0xFF00000000  # user initiated without keeping the Mac from sleeping, and latency critical


def on_battery() -> bool:
    """Asked at most twice a minute."""
    global _known
    if time.monotonic() - _known[0] > 30:
        try:
            out = subprocess.run(["/usr/bin/pmset", "-g", "batt"], capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        _known = (time.monotonic(), "Battery Power" in out)
    return _known[1]


_room: tuple[float, bool] = (-1e9, False)


def tight() -> bool:
    """Whether this Mac is short of memory: then a model of four gigabytes makes everything slow, itself included. Asked twice a minute."""
    global _room
    if time.monotonic() - _room[0] > 30:
        try:
            out = subprocess.run(["/usr/sbin/sysctl", "-n", "vm.swapusage"], capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        used = re.search(r"used = ([\d.]+)M", out)
        _room = (time.monotonic(), bool(used and float(used[1]) > 5000) or free_disk() < 2)
    return _room[1]


def free_disk() -> float:
    """Gigabytes. macOS puts memory it has no room for on the disk, and with none left there everything stands still."""
    try:
        return shutil.disk_usage(Path.home()).free / 1e9
    except OSError:
        return 99.0


class Awake:
    """No nap while the app runs, and first in line while the microphone is on."""

    def __init__(self) -> None:
        self._base = self._begin(_AWAKE, "ready for a request")
        self._live = None

    @staticmethod
    def _begin(options: int, why: str):
        try:
            from Foundation import NSProcessInfo

            return NSProcessInfo.processInfo().beginActivityWithOptions_reason_(options, why)
        except Exception:
            return None

    def listening(self, on: bool) -> None:
        from Foundation import NSProcessInfo

        if on and self._live is None:
            self._live = self._begin(_AWAKE | _QUICK, "listening")
        elif not on and self._live is not None:
            NSProcessInfo.processInfo().endActivity_(self._live)
            self._live = None


def first_in_line() -> None:
    """This thread is what the owner is waiting for, so it belongs on a fast core."""
    try:
        ctypes.CDLL("/usr/lib/libSystem.dylib").pthread_set_qos_class_self_np(0x21, 0)
    except (OSError, AttributeError):
        pass


def newest(folder: Path) -> float:
    return max((p.stat().st_mtime for p in folder.rglob("*") if p.suffix in {".py", ".html", ".toml", ".txt", ".png"}), default=0.0)


class Fresh:
    """Says when the program on disk is newer than the one that runs, and has been left alone for a moment."""

    def __init__(self, folder: Path | None = None, clock: Callable[[], float] = time.time):
        self._folder, self._clock = folder or Path(__file__).parent, clock
        self._start = newest(self._folder)

    def waited(self) -> float:
        """For how many seconds a newer version has been lying there."""
        last = newest(self._folder)
        return self._clock() - last if last > self._start else 0.0

    def due(self) -> bool:
        last = newest(self._folder)
        return last > self._start and self._clock() - last > 6


def reopen(app: Path) -> None:
    subprocess.Popen(["/bin/sh", "-c", f'sleep 1.2; /usr/bin/open -g "{app}"'], start_new_session=True)


def speed_test() -> str | None:
    """Apple's own test. It takes about fifteen seconds."""
    try:
        out = subprocess.run(["/usr/bin/networkQuality", "-s", "-c"], capture_output=True, text=True, timeout=45).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    down, up = (re.search(rf'"{k}_throughput"\s*:\s*([\d.]+)', out) for k in ("dl", "ul"))
    if not down or not up:
        return None
    return f"{float(down[1]) / 1e6:.0f} Mbps down, {float(up[1]) / 1e6:.0f} Mbps up."

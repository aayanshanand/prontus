"""Windows capture and desktop controls. Only fixed OS actions are dispatched here."""
from __future__ import annotations

import ctypes
import io
import os
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

import uiautomation as ui
from PIL import Image, ImageGrab

from prontus import config, system
from prontus.backends.base import ActionFailed
from prontus.safety import FORBIDDEN_APPS

PAGES = {
    "bluetooth": "bluetooth", "wifi": "network-wifi", "sound": "sound", "display": "display",
    "battery": "powersleep", "keyboard": "easeofaccess-keyboard", "trackpad": "devices-touchpad",
    "notifications": "notifications", "focus": "quiethours", "wallpaper": "personalization-background",
    "privacy": "privacy", "storage": "storagesense", "software update": "windowsupdate",
    "network": "network", "accounts": "yourinfo",
}
MEDIA = {"play": 0xB3, "next": 0xB0, "previous": 0xB1, "volume up": 0xAF, "volume down": 0xAE}
USER = ctypes.windll.user32


def _check(view):
    if (not view.app or view.secure_input or view.app.lower() in FORBIDDEN_APPS | {"keepass", "credentialuibroker"}
            or any(word in view.title.lower() for word in ("inprivate", "incognito", "private browsing"))
            or any(e.secure for e in view.elements)):
        raise ActionFailed("Cannot capture a private or inaccessible window")


def capture(backend, max_width=1280):
    """Return only the foreground window, with its desktop coordinate transform."""
    try:
        hwnd = ui.GetForegroundWindow()
        _check(backend.glance())
        if not hwnd or USER.IsIconic(hwnd) or hwnd != ui.GetForegroundWindow():
            raise ActionFailed("Select a visible window first")
        box = ui.GetForegroundControl().BoundingRectangle
        image = ImageGrab.grab(window=hwnd)
        _check(backend.glance())
        if hwnd != ui.GetForegroundWindow() or backend.interrupted():
            raise ActionFailed("Window changed during capture")
        width = image.width
        if width > max_width:
            image = image.resize((max_width, max(1, round(image.height * max_width / width))), Image.Resampling.LANCZOS)
        data = io.BytesIO()
        image.convert("RGB").save(data, "JPEG", quality=86)
        return data.getvalue(), width / image.width, (box.left, box.top)
    except ActionFailed:
        raise
    except Exception as exc:
        raise ActionFailed(f"Window capture failed: {exc}") from exc


def destination(extension):
    folder = config.HOME / "captures"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"Prontus-{datetime.now():%Y%m%d-%H%M%S-%f}.{extension}"


class Recorder:
    """One visible, user-confirmed recording owned by the request window."""

    def __init__(self):
        self.process = self.path = None

    @property
    def active(self):
        return self.process is not None and self.process.poll() is None

    def start(self):
        import imageio_ffmpeg

        if self.active:
            raise ActionFailed("Already recording")
        self.path = destination("mp4")
        self.process = subprocess.Popen([
            imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-n", "-f", "gdigrab", "-framerate", "15",
            "-i", "desktop", "-an", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-pix_fmt", "yuv420p",
            "-c:v", "libx264", "-preset", "ultrafast", "-t", "3600", str(self.path),
        ], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        time.sleep(0.4)
        if not self.active:
            raise ActionFailed("Could not start screen recording")

    def stop(self):
        if self.active:
            try:
                self.process.communicate(b"q", timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
                raise ActionFailed("The recording did not finish cleanly") from None
        if self.process is not None and self.process.returncode:
            raise ActionFailed("Screen recording failed")
        return self.path


def _volume(command):
    from pycaw.pycaw import AudioUtilities

    volume = AudioUtilities.GetSpeakers().EndpointVolume
    if command in {"mute", "unmute"}:
        volume.SetMute(int(command == "mute"), None)
    else:
        volume.SetMasterVolumeLevelScalar(int(command.split()[1]) / 100, None)


async def wifi(on):
    from winrt.windows.devices.radios import Radio, RadioAccessStatus, RadioKind, RadioState

    radios = [r for r in await Radio.get_radios_async() if r.kind == RadioKind.WI_FI]
    if not radios:
        raise ActionFailed("No Wi-Fi radio available")
    target = RadioState.ON if on else RadioState.OFF
    for radio in radios:
        if radio.state != target and await radio.set_state_async(target) != RadioAccessStatus.ALLOWED:
            raise ActionFailed("Windows denied radio access. Change Wi-Fi in Windows Settings.")


def session_action(backend, command):
    # Always confirm these locally, even when invoked outside the normal planner.
    label = system.describe(command).replace("the Mac", "this PC")
    if USER.MessageBoxW(None, f"{label} now?", "Prontus", 0x40134) != 6 or backend.interrupted():
        raise ActionFailed("Cancelled")
    if command == "sleep":
        if not ctypes.windll.powrprof.SetSuspendState(False, False, False):
            raise ActionFailed("Windows could not enter sleep")
    elif command.startswith("wifi "):
        import asyncio

        asyncio.run(wifi(command == "wifi on"))
    else:
        # No force flag. Applications with unsaved work can block sign-out.
        args = {"restart": ["/r", "/t", "0"], "shut down": ["/s", "/t", "0"], "log out": ["/l"]}
        program = Path(os.environ["SYSTEMROOT"]) / "System32" / "shutdown.exe"
        subprocess.run([str(program), *args[command]], check=True, creationflags=subprocess.CREATE_NO_WINDOW)


def control(backend, command):
    if not system.check(command):
        raise ActionFailed("Unknown system action")
    kind, _, value = command.partition(" ")
    if command in system.SERIOUS | {"sleep", "wifi on", "wifi off"}:
        session_action(backend, command)
    elif command == "screenshot":
        _check(backend.glance())
        hwnd = ui.GetForegroundWindow()
        image = ImageGrab.grab(all_screens=True)
        _check(backend.glance())
        if not hwnd or hwnd != ui.GetForegroundWindow() or backend.interrupted():
            raise ActionFailed("Window changed during capture")
        backend.saved = destination("png")
        image.save(backend.saved)
    elif command == "screenshot area":
        os.startfile("ms-screenclip:")  # noqa: S606
    elif kind == "record":
        recorder = getattr(backend, "recorder", None)
        if recorder is None:
            raise ActionFailed("Open the Prontus window to control recordings")
        if value == "on":
            _check(backend.glance())
            if USER.MessageBoxW(None, "Record all displays without audio for up to an hour? "
                                "Private windows and notifications will also be visible.", "Prontus", 0x40134) != 6:
                raise ActionFailed("Recording cancelled")
            recorder.start()
        else:
            backend.saved = recorder.stop()
    elif command in MEDIA:
        ui.SendKey(MEDIA[command])
    elif kind in {"mute", "unmute", "volume"}:
        _volume(command)
    elif kind == "brightness":
        import screen_brightness_control as brightness

        brightness.set_brightness("+10" if value == "up" else "-10")
    elif kind == "settings":
        os.startfile("ms-settings:" + PAGES[value])  # noqa: S606
    elif kind == "folder":
        target = "shell:RecycleBinFolder" if value == "trash" else str(Path.home() / (
            "Videos" if value == "movies" else system.FOLDERS[value]))
        os.startfile(target)  # noqa: S606
    elif kind == "dark":
        import winreg

        key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as handle:
            for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                winreg.SetValueEx(handle, name, 0, winreg.REG_DWORD, int(value == "off"))
        USER.SendMessageTimeoutW(0xffff, 0x1a, 0, "ImmersiveColorSet", 2, 500, None)
    elif command == "lock":
        if not USER.LockWorkStation():
            raise ActionFailed("Windows could not lock the session")
    elif command == "display off":
        USER.PostMessageW(0xffff, 0x112, 0xF170, 2)
    elif kind == "timer":
        backend.diary.remind("Time is up", datetime.now() + timedelta(seconds=int(value)))
    else:
        raise ActionFailed(f"No Windows control for {command}")


def make_file(name, text):
    if (not name or Path(name).name != name or ":" in name or name.rstrip(" .") != name
            or Path(name).suffix.lower() not in {".txt", ".csv", ".md", ".html", ".json", ".py", ".js", ".css"}
            or (os.path.isreserved(name) if hasattr(os.path, "isreserved") else Path(name).is_reserved())):
        raise ActionFailed("Choose a plain document name")
    folder = Path.home() / "Documents" / "Prontus"
    folder.mkdir(parents=True, exist_ok=True)
    for n in range(1, 1000):
        path = folder / (name if n == 1 else f"{Path(name).stem} {n}{Path(name).suffix}")
        try:
            with path.open("x", encoding="utf-8") as out:
                out.write(text)
            return path
        except FileExistsError:
            continue
    raise ActionFailed("Choose another file name")

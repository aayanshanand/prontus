"""Build Prontus.app on this Mac, and start it at login if the owner wants that."""

from __future__ import annotations

import hashlib
import os
import plistlib
import shutil
import subprocess
import tempfile
from importlib.resources import as_file, files
from pathlib import Path

ID = "dev.prontus.app"
APP = Path("~/Applications/Prontus.app").expanduser()
AGENT = Path(f"~/Library/LaunchAgents/{ID}.plist").expanduser()


class BuildError(Exception):
    pass


def info(command: str, version: str, fingerprint: str) -> dict:
    return {
        "CFBundleIdentifier": ID, "CFBundleName": "Prontus", "CFBundleDisplayName": "Prontus", "CFBundleExecutable": "Prontus",
        "CFBundlePackageType": "APPL", "CFBundleShortVersionString": version, "CFBundleVersion": version,
        "CFBundleIconFile": "icon", "LSMinimumSystemVersion": "13.0", "LSUIElement": True, "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "Prontus turns what you say into text on this Mac. Audio is never saved or sent.",
        "NSCalendarsFullAccessUsageDescription": "Prontus reads your calendar when you ask, and adds what you tell it to.",
        "NSRemindersFullAccessUsageDescription": "Prontus adds the reminders you ask for.",
        "NSCalendarsUsageDescription": "Prontus reads your calendar when you ask what is on.",
        "NSRemindersUsageDescription": "Prontus adds the reminders you ask for.",
        "NSAppleEventsUsageDescription": "Prontus opens apps and shows its questions.",
        "ProntusCommand": command, "ProntusFingerprint": fingerprint,
    }


def _run(*command: str) -> None:
    try:
        subprocess.run(command, check=True, capture_output=True, text=True, timeout=180)
    except FileNotFoundError as e:
        raise BuildError(f"{command[0]} is missing. Install Apple's command line tools with: xcode-select --install") from e
    except subprocess.CalledProcessError as e:
        raise BuildError(f"{Path(command[0]).name} failed: {(e.stderr or e.stdout or '').strip()[-800:]}") from e
    except subprocess.TimeoutExpired as e:
        raise BuildError(f"{Path(command[0]).name} took too long") from e


def command_path() -> str:
    found = shutil.which("prontus")
    if not found:
        raise BuildError("The prontus command is not installed yet. Run ./install.sh first.")
    return os.path.abspath(found)


def build(version: str, app: Path = APP) -> bool:
    """Build the app if anything in it changed. Returns False if it was already right, which keeps its permissions."""
    here, command = files("prontus.app"), command_path()
    parts = [here.joinpath(n).read_bytes() for n in ("launcher.m", "icon.png")]
    fingerprint = hashlib.sha256(b"\0".join([*parts, command.encode()])).hexdigest()
    plist = app / "Contents/Info.plist"
    if plist.exists() and plistlib.loads(plist.read_bytes()).get("ProntusFingerprint") == fingerprint:
        return False
    app.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=app.parent, prefix=".prontus-") as tmp:
        new = Path(tmp) / "Prontus.app"
        (new / "Contents/MacOS").mkdir(parents=True)
        (new / "Contents/Resources").mkdir()
        (new / "Contents/Info.plist").write_bytes(plistlib.dumps(info(command, version, fingerprint)))
        with as_file(here.joinpath("launcher.m")) as source, as_file(here.joinpath("icon.png")) as icon:
            _run("/usr/bin/clang", "-fobjc-arc", "-Os", "-mmacosx-version-min=13.0", "-framework", "Cocoa", str(source), "-o",
                 str(new / "Contents/MacOS/Prontus"))
            icons = Path(tmp) / "icon.iconset"
            icons.mkdir()
            for size in (16, 32, 128, 256, 512):
                for scale in (1, 2):
                    name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
                    _run("/usr/bin/sips", "-z", str(size * scale), str(size * scale), str(icon), "--out", str(icons / name))
        _run("/usr/bin/iconutil", "-c", "icns", str(icons), "-o", str(new / "Contents/Resources/icon.icns"))
        _run("/usr/bin/codesign", "--force", "--sign", "-", "--identifier", ID, str(new))
        if app.exists():
            app.rename(Path(tmp) / "old.app")
            # macOS ties permissions to the exact app. The old ones would still look switched on, and do nothing.
            for permission in ("Accessibility", "ListenEvent", "ScreenCapture"):
                subprocess.run(["/usr/bin/tccutil", "reset", permission, ID], capture_output=True, check=False)
        new.rename(app)
    return True


def starts_at_login() -> bool:
    return AGENT.exists()


def start_at_login(on: bool) -> None:
    if not on:
        AGENT.unlink(missing_ok=True)
        return
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    AGENT.write_bytes(plistlib.dumps({"Label": ID, "RunAtLoad": True, "ProgramArguments": ["/usr/bin/open", "-g", str(APP)]}))

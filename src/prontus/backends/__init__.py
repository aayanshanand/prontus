from __future__ import annotations

import sys

from prontus.backends.base import Backend


def make() -> Backend:
    if sys.platform == "darwin":
        from prontus.backends.mac import MacBackend

        return MacBackend()
    if sys.platform == "win32":
        from prontus.backends.windows import WindowsBackend

        return WindowsBackend()
    raise SystemExit("Prontus controls macOS and Windows. On this system you can run: prontus bench, or the tests.")

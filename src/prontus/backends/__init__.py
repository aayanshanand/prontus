from __future__ import annotations

import sys

from prontus.backends.base import Backend


def make() -> Backend:
    if sys.platform == "darwin":
        from prontus.backends.mac import MacBackend

        return MacBackend()
    raise SystemExit("Prontus controls macOS for now. On this system you can run: prontus bench, or the tests.")

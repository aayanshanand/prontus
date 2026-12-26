from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from prontus.types import Element, Snapshot, Step


class ActionFailed(Exception):
    """The step did not happen. The message is shown to the user and to the planner."""


class Backend(Protocol):
    """Everything the engine needs from an operating system. Add a platform by writing one of these."""

    interrupted: Callable[[], bool]  # set by the engine; long actions must check it as they go

    def apps(self) -> list[str]: ...

    def snapshot(self) -> Snapshot:
        """The front window with every control on it."""

    def glance(self) -> Snapshot:
        """Only the front app, window title and focused control. Must be cheap: it runs before every keystroke step."""

    def menu(self) -> list[Element]:
        """The front app's menu commands, including those in closed menus."""

    def refresh(self, element: Element) -> Element | None:
        """The same control as it is now, or None if it is gone or has become something else."""

    def perform(self, step: Step, element: Element | None) -> None: ...

    def screenshot(self, max_width: int = 1280) -> tuple[bytes, float, tuple[float, float]]:
        """A JPEG of the front window, how many screen points one of its pixels covers, and where it starts on the screen."""

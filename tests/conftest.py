import pytest

from prontus.backends.sim import SimApp, SimBackend
from prontus.planners.base import End, PlannerError


class Script:
    """A planner that plays back fixed replies, one list per round."""

    name = "script"

    def __init__(self, *rounds):
        self.rounds, self.asks = list(rounds), []

    def plan(self, ask):
        self.asks.append(ask)
        if not self.rounds:
            raise PlannerError("asked too often")
        yield from self.rounds.pop(0)

    def warm(self): ...
    def close(self): ...


@pytest.fixture
def script():
    return Script


@pytest.fixture
def done():
    return End("done")


@pytest.fixture
def mac():
    mail = SimApp("Mail", [("button", "Send"), ("button", "Reply"), ("field", "Message"), ("link", "Invoice 1042")])
    notes = SimApp("Notes", [("button", "New Note"), ("field", "Body")])
    safari = SimApp("Safari", [("field", "Address"), ("link", "Docs"), ("field", "Password", {"secure": True})])
    editor = SimApp("Editor", [("button", "Save"), ("button", "Export"), ("field", "Title"), ("button", "Close")])
    editor.menu = [("menuitem", "Export as PDF…"), ("menuitem", "Move to Trash")]
    term = SimApp("Terminal", [("field", "shell")])
    return SimBackend([editor, notes, mail, safari, term, SimApp("Google Chrome", []), SimApp("Visual Studio Code", [])])

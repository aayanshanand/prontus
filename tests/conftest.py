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


@pytest.fixture
def private_file():
    def check(path):
        import os

        if os.name != "nt":
            assert path.stat().st_mode & 0o777 == 0o600
            return
        import win32api
        import win32con
        import win32security as sec

        sd = sec.GetFileSecurity(str(path), sec.DACL_SECURITY_INFORMATION)
        assert sd.GetSecurityDescriptorControl()[0] & sec.SE_DACL_PROTECTED
        acl = sd.GetSecurityDescriptorDacl()
        assert acl.GetAceCount() == 1
        (kind, flags), mask, sid = acl.GetAce(0)
        token = sec.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
        assert kind == sec.ACCESS_ALLOWED_ACE_TYPE and not flags
        assert sid == sec.GetTokenInformation(token, sec.TokenUser)[0]
        assert mask & 1 and mask & 2  # FILE_READ_DATA and FILE_WRITE_DATA

    return check

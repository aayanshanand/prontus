"""Only the owner's voice, and nobody at all while the Mac is locked."""

import stat

import numpy as np
import pytest

from prontus.backends.base import ActionFailed
from prontus.careful import ALWAYS, choose
from prontus.engine import Engine
from prontus.planners.base import Ask, BadReply, End, render
from prontus.types import Snapshot, Step
from prontus.whose import FORGET, LEARN, SENTENCES, Whose

RNG = np.random.default_rng(0)
VOICES = {n: RNG.normal(size=192) for n in ("owner", "other")}


def embed(sound):
    """A sound here is only a number that says who speaks; whispering is somebody halfway."""
    who = VOICES["owner"] if sound[0] > 0 else VOICES["other"]
    if abs(sound[0]) == 2:
        who = VOICES["owner"] * 0.3 + RNG.normal(size=192)
    return who + RNG.normal(size=192) * 0.4


def said(mark):
    return np.full(16000, mark, np.float32)


@pytest.fixture
def whose(tmp_path):
    w = Whose(tmp_path, embed)
    w.begin()
    for n in range(len(SENTENCES)):
        assert w.lesson(said(2 if n == len(SENTENCES) - 1 else 1), 2.5) == ""
    return w


def test_knows_the_owner_and_nobody_else(whose, tmp_path):
    assert whose.known and whose.lessons is None
    assert all(whose.mine(said(1), s) for s in (0.5, 1.0, 1.5, 3)) and not any(whose.mine(said(-1), s) for s in (0.5, 1.0, 1.5, 3))
    assert whose.mine(said(1), 0.1) is None  # too short to say anything about
    again = Whose(tmp_path, embed)
    assert again.known and again.mine(said(1), 2) and stat.S_IMODE((tmp_path / "voice.json").stat().st_mode) == 0o600
    again.on = False
    assert again.mine(said(-1), 2) is None


def test_learning_refuses_another_voice_and_scraps(tmp_path):
    w = Whose(tmp_path, embed)
    assert w.mine(said(1), 3) is None  # nothing learned: everybody counts, as before
    w.begin()
    assert "short" in w.lesson(said(1), 0.4) and w.lesson(said(1), 2) == ""
    assert "somebody else" in w.lesson(said(-1), 2) and len(w.lessons) == 1


def test_forgetting_leaves_nothing(whose, tmp_path):
    assert whose.forget() and not whose.known and not (tmp_path / "voice.json").exists() and not whose.forget()


def test_the_words_for_it():
    for t in ("learn my voice", "Only listen to my voice.", "meri awaaz pehchano", "please recognise my voice"):
        assert LEARN.fullmatch(t), t
    for t in ("forget my voice", "listen to everyone again", "meri awaaz bhool jao"):
        assert FORGET.fullmatch(t), t
    for t in ("learn my voice mail password", "record my voice", "listen to my voice note"):
        assert not LEARN.fullmatch(t) and not FORGET.fullmatch(t), t


def test_a_locked_mac_does_nothing(mac):
    mac.locked = lambda: True
    result = Engine(mac).run("open notes")
    assert not result.ok and "locked" in result.message and mac.log == []
    mac.front.name = "loginwindow"
    mac.locked = lambda: False

    class Never:
        def plan(self, ask):
            raise AssertionError("the login screen was sent to a model")

    assert not Engine(mac, Never()).run("what do you think is heavier to carry").ok


def test_a_recited_list_of_names_is_not_what_was_said():
    first = "youtube kholo aur arijit ke gaane chal"
    assert choose(first, "YouTube, Google, WhatsApp, LinkedIn, GitHub, ChatGPT, Claude, VS Code, Google Chrome", ALWAYS, lambda t: False) == first
    assert choose("open", "Open YouTube, Gmail and WhatsApp", ALWAYS, lambda t: False) == "Open YouTube, Gmail and WhatsApp"
    assert choose("download school", "Download स्कोल्डर खोलो", ALWAYS, lambda t: True).endswith("kholo")
    assert choose("", "Volume thora kham karo", ALWAYS, lambda t: False) == "Volume thoda kam karo"


class Twice:
    """Writes nonsense first."""
    sees = True

    def __init__(self, first):
        self.asks, self.first = [], first

    def plan(self, ask: Ask):
        self.asks.append(ask)
        if len(self.asks) == 1:
            if isinstance(self.first, Exception):
                raise self.first
            yield self.first
            return
        yield Step("click", label="Export", role="button")
        yield End("done")


def test_a_reply_that_makes_no_sense_gets_a_second_try(mac):
    brain = Twice(BadReply("The model asked for a step I do not know, so I stopped."))
    assert Engine(mac, brain).run("make a file of this one for me").ok
    assert mac.log == ["click Export"] and "a step I do not know" in " ".join(brain.asks[1].done)


def test_no_picture_is_no_reason_to_give_up(mac):
    def none(max_width=1280):
        raise ActionFailed("There is no window to take a picture of")

    mac.screenshot = none
    brain = Twice(End("look"))
    assert Engine(mac, brain).run("make a file of this one for me").ok and "No picture" in " ".join(brain.asks[1].done)


def test_the_model_knows_what_the_other_windows_show():
    assert "Google Chrome (Add a contact)" in render(Ask("x", Snapshot("Notes"), around=["Google Chrome (Add a contact)"]))

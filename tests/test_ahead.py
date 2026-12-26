"""Thinking while the owner pauses: quicker when it was right, invisible when it was wrong."""

import threading
import time

from prontus.careful import ALWAYS, choose
from prontus.engine import Engine
from prontus.planners.auto import Auto
from prontus.planners.base import Ask, End, PlannerError, to_step
from prontus.safety import Verdict, judge
from prontus.types import Element, Rect, Snapshot, Step

ASKED = "write to Priya that lunch on Friday works"


class Brain:
    sees = True

    def __init__(self, seconds=0.3):
        self.asks, self.seconds, self.cancelled = [], seconds, 0

    def plan(self, ask):
        self.asks.append(ask)
        time.sleep(self.seconds)
        yield Step("click", label="Export", role="button")
        yield End("done", "ok")

    def cancel(self):
        self.cancelled += 1

    def warm(self): ...
    def close(self): ...


def _until(true, seconds=2.0):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.01)
    assert true()


def test_a_right_guess_saves_the_wait_and_asks_only_once(mac):
    brain = Brain(0.4)
    engine = Engine(mac, brain)
    engine.prepare()
    engine.prepare(ASKED)
    time.sleep(0.45)
    assert mac.log == []  # nothing is done before the request is over
    start = time.monotonic()
    result = engine.run(ASKED + ".")
    assert result.ok and len(brain.asks) == 1 and brain.cancelled == 0 and time.monotonic() - start < 0.25


def test_a_wrong_guess_is_thrown_away(mac):
    brain = Brain(0.05)
    engine = Engine(mac, brain)
    engine.prepare("write to Priya")
    _until(lambda: brain.asks)
    engine.run(ASKED)
    assert [a.request for a in brain.asks] == ["write to Priya", ASKED] and mac.log.count("click Export") <= 1 and brain.cancelled == 1


def test_another_window_means_thinking_again(mac):
    brain = Brain(0.05)
    engine = Engine(mac, brain)
    engine.prepare(ASKED)
    _until(lambda: brain.asks)
    mac.front.title = "Another page"
    engine.run(ASKED)
    assert len(brain.asks) == 2 and brain.asks[1].snap.title == "Another page"


def test_nothing_is_asked_early_when_no_model_is_needed(mac):
    brain = Brain(0)
    engine = Engine(mac, brain)
    for words in ("open notes", "scroll down", "remember that my sister is Asha", "remind me to call the bank at five", "haan",
                  "what time is it", "weather in Delhi"):
        engine.prepare(words)
    time.sleep(0.1)
    assert brain.asks == [] and mac.log == [] and not engine.memory.facts


def test_guessing_is_limited_and_changes_nothing(mac):
    brain = Brain(0.01)
    engine = Engine(mac, brain)
    before = engine.goals.now
    for words in ("write to Priya", "write to Priya that", "write to Priya that lunch", "write to Priya that lunch works"):
        engine.prepare(words)
        time.sleep(0.05)
    assert len(brain.asks) == 2 and engine.goals.now is before and mac.log == []


def test_hanging_up_does_not_wake_the_next_model():
    class Slow(Brain):
        name = "slow"

        def __init__(self):
            super().__init__()
            self.go = threading.Event()

        def plan(self, ask):
            self.asks.append(ask)
            self.go.wait(3)
            raise PlannerError("hung up")
            yield

        def cancel(self):
            self.go.set()

    first, second = Slow(), Slow()
    auto = Auto(first, second, battery=lambda: False)
    threading.Timer(0.1, auto.cancel).start()
    try:
        list(auto.plan(Ask("open it", Snapshot("Notes"))))
    except PlannerError as e:
        assert "Stopped" in str(e)
    assert len(first.asks) == 1 and second.asks == []


def test_words_the_first_ear_missed_are_kept():
    for first, second, want in (("Open v", "Open VS Code.", "Open VS Code"), ("Remind me to call the bank at", "Remind me to call the bank at five.", "Remind me to call the bank at five"),
                                ("volume thoda ka", "Volume thoda kam karo.", "Volume thoda kam karo"), ("scroll down", "school down", "scroll down")):
        assert choose(first, second, ALWAYS, lambda t, sure=first: t == sure) == want


def test_dragging(mac):
    snap = Snapshot("Figma", "Draft", [Element(0, "button", "Star", Rect(10, 10, 20, 20)), Element(1, "row", "Trash", Rect(200, 10, 20, 20))], (1440, 900))
    step = to_step({"do": "drag", "id": 0, "to_id": 1}, Ask("x", snap))
    assert (step.x, step.y, step.to) == (20, 20, (210, 20)) and judge(step, None, snap, "", True).verdict is Verdict.CONFIRM
    seen = to_step({"do": "drag", "x": 100, "y": 100, "to_x": 300, "to_y": 200}, Ask("x", snap, image=b"j", image_scale=1.5, origin=(10, 0)))
    assert (seen.x, seen.to) == (160, (460, 300)) and judge(seen, None, snap, "", True).verdict is Verdict.ALLOW
    for bad in ({"do": "drag", "id": 0}, {"do": "drag", "id": 0, "to_id": 9}, {"do": "drag", "x": 1, "y": 1, "to_x": 9, "to_y": 9}):
        try:
            to_step(bad, Ask("x", snap))
            raise AssertionError(bad)
        except PlannerError:
            pass


def test_drawing_apps_get_a_picture(mac):
    brain = Brain(0)
    engine = Engine(mac, brain)
    mac.front.title = "Landing page - Figma"
    engine.run("make the headline a little bigger than it is")
    assert brain.asks[0].image


def test_a_guess_made_at_the_last_moment_is_not_asked_twice(mac):
    brain = Brain(0.05)
    engine = Engine(mac, brain)
    engine.prepare(ASKED)
    assert engine.run(ASKED).ok and len(brain.asks) == 1


def test_five_pauses_do_not_cost_five_guesses(mac, monkeypatch):
    monkeypatch.setattr("prontus.ahead.FRESH", 0.0)
    brain = Brain(0)
    engine = Engine(mac, brain)
    for n in range(5):
        engine.prepare()
        engine.prepare(f"write to Priya that lunch works on day {n}")
        time.sleep(0.03)
    assert len(brain.asks) == 2


def test_asked_to_do_it_pointing_is_not_enough(mac):
    class Points(Brain):
        def plan(self, ask):
            self.asks.append(ask)
            yield Step("point" if len(self.asks) == 1 else "click", label="Export", role="button")
            yield End("done")

    brain = Points()
    assert Engine(mac, brain).run("I would like this document as a file to send around").ok
    assert mac.log == ["click Export"] and "only pointed" in " ".join(brain.asks[1].done)
    mac.log.clear()
    Engine(mac, Points()).run("where is the thing that makes a file of this document")
    assert mac.log == ["point Export"]


def test_half_a_command_waits_for_the_second_ear():
    from prontus.voice import plain
    names = ("Google Chrome", "Visual Studio Code")
    for sure in ("scroll down", "volume thoda kam karo", "open chrome", "volume 40", "chrome kholo"):
        assert plain(sure, names), sure
    for half in ("volume thoda ka", "download school", "Open v", "li to mail on yu", ""):
        assert not plain(half, names), half

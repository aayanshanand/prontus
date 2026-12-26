"""Words in the middle of a task, a last look before something is sent, and goals that outlive a restart."""

import threading
import time

from prontus.backends.sim import SimApp, SimBackend
from prontus.engine import Engine
from prontus.goal import Goal, Goals
from prontus.planners.base import End
from prontus.types import Step


class Mac(SimBackend):
    live = True


class Model:
    """Gives one reply after the other, and keeps what it was asked."""

    name, sees, about = "test", False, ""

    def __init__(self, *replies, slow=0.0):
        self.replies, self.asked, self.slow = list(replies), [], slow

    def plan(self, ask):
        self.asked.append(ask)
        steps, end = self.replies.pop(0) if self.replies else ([], End("done", "ok"))
        for s in steps:
            time.sleep(self.slow)
            yield s
        yield end


def form(model, answer=True, said=None):
    mac = Mac([SimApp("Safari", [("field", "Name"), ("field", "City"), ("field", "Mail"), ("button", "Submit")])])
    asked = []
    engine = Engine(mac, model, confirm=lambda why, step: asked.append(step.label) or answer)
    engine.bold = engine.few = True
    engine._settle = lambda *a, **k: None
    return mac, engine, asked


FILL = [Step("click", label="Name"), Step("type", text="Asha"), Step("click", label="City"), Step("type", text="Pune")]
SUBMIT = Step("click", label="Submit")


def test_it_looks_everything_over_before_it_submits_and_asks_once():
    model = Model(([*FILL, SUBMIT], End("done", "Submitted")), ([SUBMIT], End("done", "Submitted")))
    mac, engine, asked = form(model)
    result = engine.run("fill this with my details")
    assert result.ok and asked == ["Submit"], (result, asked)
    assert len(model.asked) == 2 and any("Held back" in n and "Submit" in n for n in model.asked[1].done)
    assert sum("Submit" in line for line in mac.log) == 1


def test_no_question_when_they_said_submit():
    model = Model(([*FILL, SUBMIT], End("done")), ([SUBMIT], End("done")))
    _, engine, asked = form(model)
    assert engine.run("fill this form and submit it").ok and not asked


def test_not_yet_leaves_it_ready():
    model = Model(([*FILL, SUBMIT], End("done")), ([SUBMIT], End("done")))
    mac, engine, _ = form(model, answer=False)
    result = engine.run("fill this with my details")
    assert "Everything is ready" in result.message and not any("Submit" in line for line in mac.log)


def test_it_stands_still_and_goes_on_with_what_was_said():
    model = Model((FILL, End("continue")), ([], End("done", "ok")), slow=0.15)
    mac, engine, _ = form(model)
    out = []
    worker = threading.Thread(target=lambda: out.append(engine.run("fill this with my details")))
    worker.start()
    while not mac.log:
        time.sleep(0.01)
    engine.hold(True)
    time.sleep(0.25)
    count = len(mac.log)
    time.sleep(0.5)
    assert engine.held and len(mac.log) == count, "nothing happens while they speak"
    assert engine.task == "fill this with my details"
    assert engine.add("no, my city is Goa") and not engine.held
    worker.join(8)
    assert out and "no, my city is Goa" in model.asked[1].request


def test_waiting_ends_with_stop():
    model = Model((FILL, End("done")), slow=0.1)
    mac, engine, _ = form(model)
    out = []
    worker = threading.Thread(target=lambda: out.append(engine.run("fill this with my details")))
    worker.start()
    while not mac.log:
        time.sleep(0.01)
    engine.hold(True)
    time.sleep(0.2)
    engine.stop()
    worker.join(3)
    assert out[0].message == "Stopped."


def test_an_unfinished_goal_outlives_a_restart(tmp_path):
    path, one = tmp_path / "goal.json", Goals()
    one.back(path)
    one.now = Goal("collect ten prices", parts=["find", "note"], at=1, kept=["Rs 200"])
    one.note([], "half done", False)
    assert path.stat().st_mode & 0o077 == 0
    two = Goals()
    two.back(path)
    assert (two.now.text, two.now.at, two.now.kept) == ("collect ten prices", 1, ["Rs 200"])
    assert two.hear("go on")[1]
    two.note([], "done", True)
    assert not path.exists()
    path.write_text("broken")
    Goals().back(path)

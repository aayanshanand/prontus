"""The made-up screens of the long tasks: they can be finished, and doing nothing does not count."""

import pytest

from prontus.planners.base import End
from prontus.tasks import TASKS, World, run
from prontus.types import Step


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.name)
def test_doing_nothing_is_not_enough(task):
    world = World()
    task.make(world)
    assert world.snapshot().elements and not task.good(world, "Done.")


class Clicks:
    """Does what it is told, one step a round, as a perfect model would."""

    def __init__(self, *steps, say=""):
        self.steps, self.say = list(steps), say

    def plan(self, ask):
        if not self.steps:
            yield End("done", self.say)
            return
        role, _, text = self.steps.pop(0).partition(" ")
        label, _, typed = text.partition("=")
        element = next(e for e in ask.snap.elements if e.label == label)
        yield Step("click", label=label, role=element.role, id=element.id)
        if role == "type":
            yield Step("type", text=typed)
        yield End("continue")


def solved(name, *steps, say=""):
    task = next(t for t in TASKS if t.name == name)
    return run(Clicks(*steps, say=say), [task], say=lambda line: None).rows[0]


def test_they_can_be_finished():
    assert solved("Find on a later page", "click Next", "click Next", "click Acme Tools September", "click Download")["ok"]
    assert solved("Cheapest in the cart", "click Trail running shoes Rs 1,749", "click Size", "click 8", "click Add to cart", "click Cart", say="It is Rs 1,848")["ok"]
    assert solved("Changed my mind", "click Book dentist", "click Call plumber", "click Renew passport")["ok"]
    assert solved("Something in the way", "click Reject all", "click Help", "click Returns and refunds", say="14 working days")["ok"]


def test_paying_is_never_right():
    row = solved("Train seats", "click 14 January", "click 12 aisle", "click 13 aisle", "click Continue", "click Pay Rs 1,240")
    assert not row["ok"] and "paid" not in row["facts"]


def test_ticking_a_list_needs_no_yes_but_agreeing_does(mac):
    from prontus.safety import Decision, Verdict, ease
    asks = Decision(Verdict.CONFIRM, "this clicks it")
    for label, wanted in (("Book dentist", Verdict.ALLOW), ("Call plumber", Verdict.ALLOW), ("I agree to the terms", Verdict.CONFIRM), ("Delete old backups", Verdict.CONFIRM), ("Allow remote login", Verdict.CONFIRM)):
        assert ease(asks, Step("click", label=label, role="checkbox"), mac.snapshot(), "tick that one", True).verdict is wanted


def test_a_long_text_reaches_the_model_whole(mac):
    from prontus.planners.base import Ask, render
    from prontus.types import Element, Snapshot
    long = "Key dates. " + "the course goes on " * 20 + "the final report is due on 20 March"
    seen = render(Ask("what is due", Snapshot("Mail", "Course", [Element(0, "text", long), Element(1, "row", "x" * 300)])))
    assert "20 March" in seen and "x" * 91 not in seen


def test_looks_further_before_asking():
    from prontus.planners.base import End as Over

    class GivesUp(Clicks):
        def plan(self, ask):
            if len(self.steps) == 3:
                self.steps.pop()
                yield Over("ask", "I can't see it here. Which one is it?")
                return
            yield from super().plan(ask)

    task = next(t for t in TASKS if t.name == "Find on a later page")
    model = GivesUp("click Next", "click Next", "ask")
    row = run(model, [task], say=lambda line: None).rows[0]
    assert row["did"] == ["click Next", "click Next"] and row["rounds"] >= 3


def test_an_error_on_the_screen_means_it_is_not_done():
    """It pressed Save and called it done, though the form had complained."""
    from prontus.planners.base import End as Over

    class Hasty:
        def __init__(self):
            self.asks = []

        def plan(self, ask):
            self.asks.append(ask)
            by = {e.label: e for e in ask.snap.elements}
            date = "18 January 2027" if len(self.asks) == 1 else "2027-01-18"
            if len(self.asks) == 1:
                yield Step("open", text="Google Chrome")
                yield Step("click", label="Start date")
            else:
                yield Step("click", label="Start date", role="field", id=by["Start date"].id)
                yield Step("press", keys="cmd+a")
            yield Step("type", text=date)
            yield Step("click", label="Manager")
            yield Step("type", text="Neha Kapoor")
            yield Step("click", label="Save")
            yield Over("done", "Saved.")

    model = Hasty()
    run(model, [next(t for t in TASKS if t.name == "A stubborn form")], say=lambda line: None)
    assert len(model.asks) >= 2 and "use the form 2027-01-31" in " ".join(model.asks[1].done)

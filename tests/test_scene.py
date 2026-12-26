"""What is where, and what was before."""

import time

from prontus import past, scene
from prontus.planners.base import Ask, render
from prontus.reflex import Reflex
from prontus.types import Element, Rect, Snapshot

WINDOW = Rect(0, 0, 1400, 900)


def shop():
    things = [("button", "Menu", 20, 10, 60, 30), ("field", "Search", 400, 10, 500, 30), ("link", "Cart", 1300, 10, 60, 30),
              ("link", "Shoes", 20, 200, 120, 20), ("link", "Shirts", 20, 240, 120, 20)]
    for n, name in enumerate(("Red shoes Rs 1,899", "Blue shoes Rs 2,499", "Green shoes Rs 999")):
        things += [("link", name, 350 + 330 * n, 400, 260, 24), ("button", "Add to cart", 350 + 330 * n, 440, 120, 30)]
    return Snapshot("Google Chrome", "Shoes", [Element(n, role, label, Rect(x, y, w, h)) for n, (role, label, x, y, w, h) in enumerate(things)], (1440, 900), window=WINDOW)


def test_the_model_reads_the_window_as_it_is_laid_out():
    text = render(Ask("add the blue ones", shop(), kind="shopping"))
    assert text.index("Along the top:") < text.index("On the left:") < text.index("In the middle:")
    assert "App: Google Chrome (shopping)" in text and "Laid out: along the top" in text
    assert '8 button "Add to cart" (at "Blue shoes Rs 2,499")' in text and '10 button "Add to cart" (at "Green shoes' in text
    assert '0 button "Menu"\n' in text  # the only one of its name needs no more


def test_without_places_it_stays_a_plain_list():
    bare = Snapshot("Notes", "", [Element(0, "button", "Save"), Element(1, "button", "Save")], window=None)
    assert "Along the top" not in render(Ask("save", bare)) and scene.layout(bare) == ""


def test_places_in_words():
    for said, name, places in (("the save button on the top right", "save", {"top", "right"}), ("download at the bottom", "download", {"bottom"}),
                               ("upar wala add to cart", "add to cart", {"top"}), ("the left save", "save", {"left"})):
        assert scene.aim(said) == (name, places), said
    assert scene.aim("save") is None and scene.aim("log in to the bank") is None


def test_clicks_the_one_at_that_place():
    reflex = Reflex(["Notes"])
    snap = shop()
    assert reflex.parse("click add to cart on the right", snap)[0].id == 10
    assert reflex.parse("click on the add to cart button on the left", snap)[0].id == 6
    assert scene.pick([e for e in snap.elements if e.label == "Add to cart"], {"top"}, WINDOW) is None  # all on one line


def row(said, days, **more):
    return {"at": time.time() - days * 86400, "said": said, "ok": True, "reply": "", "tier": "planner", "steps": ["Go to x"], "app": "Google Chrome"} | more


ROWS = [row("find cheap flights to Goa in January", 2, steps=["Go to google flights", "Click “Cheapest”"]), row("play tum mile on youtube", 1, good=True, steps=["Open YouTube", "Click “Tum Mile”"]),
        row("mail the report to Priya", 5, app="Mail"), row("write a leave mail to my manager", 9, app="Mail", good=False, steps=["Press cmd+n", "Type 80 characters"]),
        *(row(f"open tab number {n}", 3) for n in range(6))]


def test_finds_what_belongs_to_it():
    assert "Goa" in past.related(ROWS, "book the flights to Goa now")[0]["said"]
    told = past.lines(ROWS, "write a mail to my manager about leave", "Mail")
    assert "leave mail" in told[0] and "not right" in told[0] and "9 days ago, in Mail" in told[0]
    assert past.lines(ROWS, "what is the capital of Peru") == []


def test_words_that_point_back():
    assert "yesterday" in past.lines(ROWS, "play the song from yesterday again")[0] and "That worked" in past.lines(ROWS, "play the song from yesterday again")[0]
    assert past.looks_back("kal wala gaana phir se chalao") and not past.looks_back("open notes")
    assert past.lines([row("play tum mile", 0.0001)], "play tum mile again") == []  # that is still remembered word for word


def test_the_past_and_the_kind_of_app_reach_the_model(mac):
    from prontus.engine import Engine
    from prontus.planners.base import End

    class Model:
        def plan(self, ask):
            self.ask = ask
            yield End("done", "ok")

    model = Model()
    engine = Engine(mac, model)
    engine.history.rows = list(ROWS)
    mac.kind = lambda name: "productivity"
    engine.run("book those flights to Goa for two people")
    assert "flights to Goa" in model.ask.past[0] and model.ask.kind == "productivity"
    engine.history.on = False
    engine.run("book those flights to Goa for three people")
    assert model.ask.past == []


def test_return_searches_in_a_search_field_and_sends_in_a_message():
    from prontus.safety import Verdict, judge
    from prontus.types import Step

    def verdict(label, value="Rahul slides", app="Mail"):
        snap = Snapshot(app, "Inbox", [Element(0, "field", label, Rect(1, 1, 9, 9), value=value, focused=True)])
        return judge(Step("press", keys="return"), None, snap, "", True).verdict

    assert verdict("Search") is Verdict.ALLOW and verdict("Search or start a new chat", app="WhatsApp") is Verdict.ALLOW
    assert verdict("Type a message", app="WhatsApp") is Verdict.CONFIRM and verdict("Message to Priya") is Verdict.CONFIRM
    assert verdict("Research notes for Priya") is Verdict.CONFIRM

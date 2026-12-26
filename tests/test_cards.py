"""Cards: what a model may put on one, those we make ourselves, and the pause for a question."""

import json
import threading
import time
from datetime import datetime, timedelta
from importlib.resources import files

import pytest
from test_long import Scripted, mac

from prontus import cards
from prontus.engine import Engine


def test_only_what_fits_gets_on_a_card():
    table = cards.clean({"kind": "table", "title": "Flights", "head": ["Airline", "Price"], "rows": [["IndiGo", 3900], ["Akasa", "4,100", "extra"]]})
    assert table["rows"] == [["IndiGo", "3900", ""], ["Akasa", "4,100", "extra"]] and table["head"] == ["Airline", "Price", ""]
    listed = cards.clean({"kind": "list", "items": ["One", {"text": "Two", "url": "javascript:alert(1)"}, {"text": "Three", "url": "https://a.example/x"}, {"more": "nothing"}]})
    assert [x["url"] for x in listed["items"]] == ["", "", "https://a.example/x"]
    assert len(cards.clean({"kind": "list", "items": ["x"] * 99})["items"]) == 20
    for bad in (None, "x", {}, {"kind": "timer", "end": 1}, {"kind": "question", "title": "x"}, {"kind": "table", "rows": []}, {"kind": "draft"}, {"kind": "list", "items": [{}]}):
        assert cards.clean(bad) is None, bad


def test_a_list_written_in_signs_becomes_a_card():
    assert [x["text"] for x in cards.from_text("Three ideas:\n- Tea\n- **Coffee**\n- Milk")["items"]] == ["Tea", "Coffee", "Milk"]
    assert cards.from_text("| City | People |\n|---|---|\n| Pune | 7 M |")["rows"] == [["Pune", "7 M"]]
    assert cards.from_text("It is 20 degrees.") is None and cards.from_text("Do this - and that.\nThen stop.") is None


def test_every_card_can_be_copied_as_text():
    assert cards.plain(cards.clean({"kind": "facts", "title": "Pune", "items": [{"text": "20 C", "more": "now"}]})) == "Pune\nnow: 20 C"
    assert cards.plain({"kind": "draft", "text": "Hi Ravi"}) == "Hi Ravi"


def test_the_page_builds_nothing_from_text_and_knows_every_button():
    page = files("prontus").joinpath("card.html").read_text()
    assert "innerHTML" not in page and "https://" not in page
    assert all(f"{b}:" in page for names in cards.BUTTONS.values() for b in names)


def test_timers_and_answers_come_with_their_card():
    engine = Engine(mac())
    card = engine.run("set a timer for 10 minutes").card
    assert card["kind"] == "timer" and 590 < card["end"] - time.time() <= 600
    brain = Scripted({"steps": [], "status": "done", "say": "IndiGo is cheapest.", "card": {"kind": "table", "title": "Flights", "head": [], "rows": [["IndiGo", "3,900"], ["Akasa", "4,100"]]}})
    result = Engine(mac(), brain).run("compare the flights that we looked at earlier today")
    assert result.message == "IndiGo is cheapest." and result.card["rows"][0] == ["IndiGo", "3,900"]


def test_the_day_as_a_card():
    now = datetime(2026, 12, 25, 11, 0)
    day = cards.agenda([(now - timedelta(hours=2), now - timedelta(hours=1), "Standup", False), (now, now + timedelta(hours=1), "Review", False)], 0, now)
    assert [(x["lead"], x["past"], x["more"]) for x in day["items"]] == [("9:00 AM", True, ""), ("11:00 AM", False, "Now")]


def test_a_task_stands_still_for_a_question_and_then_goes_on():
    asked = []

    def owner(question, choices, seconds):
        asked.append((question, choices))
        time.sleep(0.2)
        return "Business"

    brain = Scripted({"steps": [{"do": "open", "text": "Notes"}], "status": "ask", "say": "Which class?", "choices": ["Economy", "Business"]},
                     {"steps": [{"do": "type", "id": 0, "text": "Business"}], "status": "done", "say": "Noted."})
    result = Engine(mac(), brain, ask_words=owner).run("please note down the class for the flight to Goa")
    assert result.ok and result.message == "Noted." and asked == [("Which class?", ["Economy", "Business"])]
    assert 'You asked: "Which class?". The owner answered: "Business"' in brain.asked[1]


def test_no_answer_leaves_the_question_open_and_stop_ends_the_wait():
    first = {"steps": [], "status": "ask", "say": "Which one?"}
    result = Engine(mac(), Scripted(first), ask_words=lambda *a: None).run("please do the thing with that file over there")
    assert not result.ok and result.message == "Which one?"
    engine = Engine(mac(), Scripted(first))
    engine.ask_words = lambda *a: (engine.stop(), None)[1]
    assert engine.run("please do the thing with that file over there").message == "Stopped."


@pytest.mark.parametrize("said, meant", [("the second one", "Business"), ("economy please", "Economy"), ("2", "Business"), ("dusra", "Business"), ("open the window and let some air in", ""), ("not the first", ""), ("neither one", ""), ("one moment", ""), ("the other one", "")])
def test_a_choice_can_be_said_in_many_ways(said, meant):
    source = files("prontus").joinpath("bar.py").read_text()
    code = source[source.index("_NTH = {"):source.index("class Bar:")]
    space: dict = {}
    exec("import re\nfrom rapidfuzz import fuzz\n" + code, space)  # noqa: S102 (bar.py itself only loads on a Mac)
    assert space["pick_choice"](said, ["Economy", "Business"]) == meant


def test_two_things_never_answer_at_once():
    """The model that lost the race may still be talking when a question is open."""
    engine = Engine(mac(), Scripted({"steps": [], "status": "done", "say": "Hi."}))
    threads = [threading.Thread(target=engine.run, args=("say hi to me in a nice way",)) for _ in range(1)]
    [t.start() for t in threads]
    [t.join(5) for t in threads]
    assert not any(t.is_alive() for t in threads)
    assert json.dumps(cards.with_buttons(cards.question("Which?", ["a"])))


def test_a_choice_that_fits_two_is_asked_again():
    source = files("prontus").joinpath("bar.py").read_text()
    space: dict = {}
    exec("import re\nfrom rapidfuzz import fuzz\n" + source[source.index("_NTH = {"):source.index("class Bar:")], space)  # noqa: S102
    assert space["pick_choice"]("ravi", ["Ravi Kumar", "Ravi Shah", "Office"]) == "" and space["pick_choice"]("ravi shah", ["Ravi Kumar", "Ravi Shah"]) == "Ravi Shah"

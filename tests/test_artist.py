# ruff: noqa: E501
"""Drawing in the owner's app: from shapes to lines, where they go, and never calling a chosen tool a drawing."""

import math

import pytest

from prontus import artist
from prontus.careful import choose
from prontus.engine import Engine
from prontus.intent import ends_share, wants_share
from prontus.planners.base import Ask, BadReply, End, to_step
from prontus.types import Element, Rect, Snapshot, Step

CAR = """Here: <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><g transform="translate(10,10)"><path d="M10 50 h160 v-20 l-30 -5 q-20 -25 -50 -25 t-50 25 z" fill="#c00" stroke="black" stroke-width="2"/>
<circle cx="50" cy="55" r="14"/><circle cx="130" cy="55" r="14" style="fill:gray"/></g><script>alert(1)</script><image href="http://x/y.png"/></svg>"""


def test_shapes_are_read_and_nothing_else():
    shapes, wide, high = artist.read(CAR)
    assert (len(shapes), wide, high) == (3, 200, 100) and shapes[0].fill == (0.8, 0, 0) and shapes[0].stroke == (0, 0, 0)
    assert shapes[1].lines[0][0] == pytest.approx((74, 65))
    for bad in ("draw a car", "<svg></svg>", "<svg viewBox='0 0 9 9'><circle", '<!DOCTYPE x [<!ENTITY a "b">]><svg><circle r="3"/></svg>'):
        with pytest.raises(ValueError):
            artist.read(bad)


def test_curves_end_where_they_should():
    one = artist._path("M0 0 C10 0 10 10 20 10 S 30 20 40 20 a10 10 0 0 1 20 0 A5 5 0 0110 10z")[0]
    assert (40.0, 20.0) in [tuple(round(v, 6) for v in p) for p in one] and one[-1] == (0, 0) and any(math.dist(p, (60, 20)) < 1e-6 for p in one)
    half = artist._arc((0, 0), (20, 0), 10, 10, 0, False, True)
    assert min(p[1] for p in half) == pytest.approx(-10, abs=0.3) and all(abs(math.dist(p, (10, 0)) - 10) < 1e-6 for p in half)


def test_it_stays_on_the_page_and_hides_what_is_behind():
    shapes, wide, high = artist.read('<svg viewBox="0 0 100 100"><rect x="10" y="40" width="80" height="20"/><circle cx="50" cy="50" r="25" fill="white"/></svg>')
    area = Rect(400, 200, 500, 400)
    lines = artist.strokes(artist.placed(shapes, wide, high, area))
    assert all(area.x <= x <= area.x + area.w and area.y <= y <= area.y + area.h for one in lines for x, y in one)
    assert len(lines) > 2 and sum(map(len, lines)) < artist.MOST_POINTS + 50
    middle = area.center
    assert not any(math.dist(p, middle) < 60 for one in lines for p in one)  # the bar behind the circle is not seen through it


def test_the_page_is_the_empty_part_of_the_window():
    window = Rect(0, 0, 1200, 800)
    around = [Element(i, "button", f"Tool {i}", rect=Rect(10, 60 + 40 * i, 160, 30)) for i in range(17)] + [Element(30, "text", "Format", rect=Rect(1000, 60, 190, 700))]
    page = artist.room([*around, Element(40, "group", "Canvas", rect=Rect(0, 0, 1200, 800))], window)
    assert page.x >= 170 and page.x + page.w <= 1000 and page.w > 700 and page.h > 600


def test_ink_is_looked_for():
    window, line = Rect(0, 0, 100, 100), [(float(x), 50.0) for x in range(10, 90, 4)]
    white = bytes([255]) * 10000
    drawn = bytearray(white)
    for x in range(10, 90):
        drawn[50 * 100 + x] = 0
    assert artist.inked(white, bytes(drawn), 100, 100, window, line) == 1 and artist.inked(white, white, 100, 100, window, line) == 0


def test_the_step_is_checked():
    step = to_step({"do": "sketch", "name": "car", "text": CAR}, Ask("draw a car", Snapshot("Notes")))
    assert step.kind == "sketch" and step.describe() == "Draw car"
    with pytest.raises(BadReply):
        to_step({"do": "sketch", "name": "car", "text": "a nice car"}, Ask("draw a car", Snapshot("Notes")))


@pytest.mark.parametrize("text", ["draw a car", "draw doraemon", "now draw a cat with the pencil", "ek cat ka drawing banao"])
def test_choosing_a_tool_is_not_a_drawing(mac, script, text):
    pick = [Step("click", label="New Note", role="button"), End("done", say="Ready for you to draw.")]
    mac.front = mac._apps["Notes"]
    planner = script(pick, [Step("sketch", label="car", text=CAR), End("done", say="Drew it.")])
    result = Engine(mac, planner).run(text)
    assert result.ok and any(x.startswith("sketch") for x in mac.log) and "nothing has been drawn" in " ".join(planner.asks[1].done)


def test_an_arrow_on_the_screen_is_something_else(mac, script):
    planner = script([End("done", say="There.")])
    assert Engine(mac, planner).run("draw an arrow to the save button").ok and len(planner.asks) == 1


def test_it_does_not_draw_in_the_finder(mac, script):
    from prontus import safety

    assert safety.judge(Step("sketch", label="car", text=CAR), None, Snapshot("Finder"), "draw a car", True).verdict is safety.Verdict.REFUSE
    assert safety.judge(Step("sketch", label="car", text=CAR), None, Snapshot("Notes"), "draw a car", True).verdict is safety.Verdict.ALLOW


@pytest.mark.parametrize("heard", ["YouTube WhatsApp VS Code Claude LinkedIn Gmail", "YouTube, WhatsApp, VS Code, Claude, LinkedIn, Gmail.", "WhatsApp, VS Code, Claude"])
def test_a_recited_list_is_not_a_request(heard):
    assert choose("hmm", heard, ("Notes",), lambda t: False) == "hmm" and choose("", heard, (), lambda t: False) == ""


@pytest.mark.parametrize("text", ["share my screen", "share screen", "screen share", "start sharing", "Can you share the screen with me please?", "chair my screen", "share the scream", "ab screen share chalu karo", "screen ko share karo", "I want to share my screen now"])
def test_sharing_is_understood_however_it_is_heard(text):
    assert wants_share(text)


@pytest.mark.parametrize("text", ["share this screenshot with Rahul", "how do I share my screen on zoom", "don't share my screen", "stop sharing my screen", "share the file", "share my screen on Google Meet", "open the window"])
def test_and_when_it_is_not_meant(text):
    assert not wants_share(text)


def test_ending_it():
    assert ends_share("okay stop sharing my screen now") and ends_share("screen share band kar do") and not ends_share("don't stop sharing") and not ends_share("stop the music")

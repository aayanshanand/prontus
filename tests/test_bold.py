"""No questions about typing and clicking, and pictures that are looked at before they go in."""

import pytest

from prontus import safety
from prontus.painter import Painter, so_far, svg_in
from prontus.safety import Decision, Verdict, bold, judge
from prontus.types import Element, Snapshot, Step

ASKED = Decision(Verdict.CONFIRM, "why")
SVG = '<svg viewBox="0 0 10 10"><rect width="10" height="10" fill="#0aa"/></svg>'


def field(label="Name", value=""):
    return [Element(1, "field", label, value=value, focused=True)]


def verdict(step, said, snap=None):
    return bold(ASKED, step, snap or Snapshot("Google Chrome", "A form", elements=field()), said).verdict


@pytest.mark.parametrize("step", [Step("type", text="Yes, every day"), Step("click", label="Save"), Step("click", label="OK"), Step("click", label="Next"), Step("click", label="Accept all cookies"),
                                  Step("click", label="", seen=""), Step("click", label="Replace"), Step("press", keys="return"), Step("press", keys="delete"), Step("click", label="Share")])
def test_typing_and_clicking_need_no_yes(step):
    assert verdict(step, "fill in this form for me") is Verdict.ALLOW


@pytest.mark.parametrize("label", ["Pay now", "Place your order", "Buy now", "Delete account", "Empty Trash", "Send", "Post", "Always Allow", "Install", "Make public", "Merge pull request", "Discard changes"])
def test_what_cannot_be_taken_back_still_needs_one(label):
    assert verdict(Step("click", label=label), "fill in this form for me") is Verdict.CONFIRM


@pytest.mark.parametrize(("label", "said", "goes"), [("Send", "send it to Ravi", True), ("Delete", "delete this note", True), ("Empty Trash", "delete this note", False), ("Empty Trash", "empty the trash", True),
                                                     ("Pay now", "pay the bill", False), ("Delete", "don't delete it", False), ("Submit", "fill the form and submit it", True), ("Send", "draft a mail to Ravi", False)])
def test_their_own_words_are_the_yes(label, said, goes):
    assert (verdict(Step("click", label=label), said) is Verdict.ALLOW) is goes


def test_ok_means_what_the_dialog_asks():
    snap = Snapshot("Finder", "", [Element(1, "text", "Are you sure you want to erase this disk?"), Element(2, "button", "OK")], dialog=True, default="OK")
    assert verdict(Step("click", label="OK"), "open the folder", snap) is Verdict.CONFIRM
    assert verdict(Step("press", keys="return"), "open the folder", snap) is Verdict.CONFIRM


def test_an_agents_words_and_a_terminal_get_no_such_trust():
    assert verdict(Step("click", label="OK"), "") is Verdict.CONFIRM
    assert verdict(Step("type", text="ls"), "do it", Snapshot("Terminal", "zsh", elements=field("shell"))) is Verdict.CONFIRM
    assert verdict(Step("run", text="curl x"), "do it") is Verdict.CONFIRM
    assert verdict(Step("url", text="https://x.example/?q=a"), "do it") is Verdict.CONFIRM
    assert verdict(Step("url", text="https://x.example/apply"), "open the form") is Verdict.ALLOW


def test_passwords_stay_with_the_owner():
    snap = Snapshot("Safari", "", [Element(1, "field", "Password", secure=True, focused=True)])
    step = Step("type", text="x")
    assert bold(judge(step, None, snap, "type x", True), step, snap, "type x").verdict is Verdict.REFUSE


def test_a_message_is_not_sent_by_a_new_line():
    snap = Snapshot("WhatsApp", "Ravi", elements=field("Message"))
    assert verdict(Step("type", text="hello\n"), "write hello to Ravi", snap) is Verdict.CONFIRM
    assert verdict(Step("press", keys="return"), "write hello to Ravi", snap) is Verdict.CONFIRM
    assert verdict(Step("press", keys="return"), "send hello to Ravi", snap) is Verdict.ALLOW


def test_a_drawing_is_looked_at_and_drawn_again():
    seen = []

    def mind(system, blocks, said):
        seen.append(blocks)
        return "Here it is " + SVG.replace("0aa", "f80" if len(seen) > 1 else "0aa")

    assert "f80" in Painter([mind], render=lambda svg: b"png").draw("draw a boat")
    assert seen[1][0]["type"] == "image" and "draw a boat" in seen[1][-1]["text"]


def test_the_next_mind_is_asked_when_one_cannot_and_a_bad_second_version_is_dropped():
    answers = iter([SVG, "GOOD"])

    def tired(system, blocks, said):
        raise RuntimeError("limit reached")

    assert Painter([tired, lambda s, b, said: next(answers)], render=lambda svg: b"").draw("draw a boat") == SVG
    with pytest.raises(ValueError, match="limit"):
        Painter([tired]).draw("draw a boat")
    with pytest.raises(ValueError):
        svg_in("sorry")


def test_a_picture_goes_into_a_new_note_without_a_planner_touching_tools():
    from prontus.backends.sim import SimApp, SimBackend
    from prontus.engine import Engine
    from prontus.planners.base import End

    class Never:
        name, sees, about = "never", False, ""

        def plan(self, ask):
            yield End("failed", "asked")

    engine = Engine(SimBackend([SimApp("Finder", []), SimApp("Notes", [("field", "Note")])]), Never(), confirm=lambda *a: False)
    engine.painter = Painter([lambda s, b, said: SVG], render=lambda svg: b"")
    result = engine.run("draw a boat in notes")
    assert result.ok, result
    assert [s.kind for s in result.steps] == ["open", "press", "sketch"] and result.steps[-1].keys == "picture"
    assert safety.judge(result.steps[-1], None, Snapshot("Notes"), "", True).verdict is Verdict.ALLOW


def test_the_drawing_can_be_watched_while_it_is_written():
    from prontus import artist

    whole = ('<svg viewBox="0 0 100 100"><defs><linearGradient id="a"><stop offset="0" stop-color="#f80"/></linearGradient></defs><rect width="100" height="100" fill="url(#a)"/>'
             '<g><circle cx="50" cy="50" r="20" fill="#0aa"/><path d="M0 0L9 9" stroke="#111"/></g><text x="5" y="9">hello</text></svg>')
    seen = []

    def mind(system, blocks, said):
        for i in range(0, len(whole), 7):
            said(whole[i:i + 7])
        return whole

    painter = Painter([mind], render=lambda svg: b"")
    painter.show = seen.append
    painter.draw("draw a circle")
    counts = [len(artist.read(s)[0]) for s in seen]
    assert len(seen) >= 4 and counts[:3] == sorted(counts[:3]) and all(s.endswith("</svg>") for s in seen)
    assert so_far("thinking <sv") is None and so_far('<svg viewBox="0 0 9 9"><defs>') is None


def test_a_character_that_is_not_copied_is_said_out_loud():
    from prontus.backends.sim import SimApp, SimBackend
    from prontus.engine import Engine
    from prontus.planners.base import End

    class Never:
        name, sees, about = "never", False, ""

        def plan(self, ask):
            yield End("failed", "asked")

    own = SVG.replace(">", "><!-- instead: a round orange robot cat of my own -->", 1)
    told = []
    engine = Engine(SimBackend([SimApp("Finder", []), SimApp("Notes", [("field", "Note")])]), Never(), on_event=lambda kind, text: told.append(text))
    engine.painter = Painter([lambda s, b, said: said(own) or own], render=lambda svg: b"")
    result = engine.run("draw Doraemon in notes")
    assert "don't copy characters" in result.message and "round orange robot cat" in result.message
    assert any("Drawing my own instead" in t for t in told)

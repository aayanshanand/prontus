import pytest

from prontus.reflex import Reflex, clean, parse_keys
from prontus.types import Element, Rect, Snapshot

APPS = ["Notes", "Google Chrome", "Visual Studio Code", "Safari", "Finder", "Microsoft Word", "Microsoft Excel", "Mail"]


def screen(app="Editor", *controls):
    return Snapshot(app, elements=[Element(i, r, label, Rect(0, i * 40, 100, 30)) for i, (r, label) in enumerate(controls)])


def brief(steps):
    return None if steps is None else [(s.kind, s.text or s.keys or s.label or s.direction) for s in steps]


SAVE = screen("Editor", ("button", "Save"), ("button", "Export"), ("field", "Search"), ("tab", "History"))


@pytest.mark.parametrize("said, expected", [
    ("open notes", [("open", "Notes")]),
    ("Could you open Chrome please", [("open", "Google Chrome")]),
    ("open notes and type Hello World", [("open", "Notes"), ("type", "Hello World")]),
    ("open notes, press command n, then type hi there", [("open", "Notes"), ("press", "cmd+n"), ("type", "hi there")]),
    ("type I love cats and dogs", [("type", "I love cats and dogs")]),
    ("type hello, world", [("type", "hello, world")]),
    ('type "save and then close" and press enter', [("type", "save and then close"), ("press", "return")]),
    ("scroll down a little", [("scroll", "down")]),
    ("scroll to the top", [("press", "cmd+up")]),
    ("press command shift t", [("press", "cmd+shift+t")]),
    ("press tab twice", None),
    ("press tab three times", [("press", "tab")] * 3),
    ("go to github.com/openai", [("url", "https://github.com/openai")]),
    ("open youtube", [("url", "https://www.youtube.com")]),
    ("search youtube for lofi beats", [("url", "https://www.youtube.com/results?search_query=lofi+beats")]),
    ("google best biryani & kebab", [("url", "https://www.google.com/search?q=best+biryani+%26+kebab")]),
    ("click save", [("click", "Save")]),
    ("click the export button", [("click", "Export")]),
    ("where is export", [("point", "Export")]),
    ("history", [("click", "History")]),
    ("type see you now", [("type", "see you now")]),
    ("type hello, thanks", [("type", "hello, thanks")]),
    ("open notes and type hi there and press enter", [("open", "Notes"), ("type", "hi there"), ("press", "return")]),
    ('open notes and type "a and b" then press command s', [("open", "Notes"), ("type", "a and b"), ("press", "cmd+s")]),
    ("press down 3 times", [("press", "down")] * 3),
    ("press down six times", [("press", "down")] * 6),
    ("open vs code", [("open", "Visual Studio Code")]),
    ("open notes.app", [("open", "Notes")]),
    ("google maps", [("url", "https://www.google.com/maps")]),
    ("open google", [("url", "https://www.google.com")]),
    ("undo", [("press", "cmd+z")]),
])
def test_plain_commands(said, expected):
    if said == "press tab twice":
        expected = [("press", "tab")] * 2
    assert brief(Reflex(APPS).parse(said, SAVE)) == expected


@pytest.mark.parametrize("said", [
    "", "write an email to Ravi about the delay", "open the latest invoice", "clean up my desktop",
    "open notes and write a poem", "open microsoft", "click the thing on the left", "reply that I will be late",
    "what does this error mean", "press the big red one", "search for cheap flights", "send it",
    "type I want to copy and paste", "type open the door and close the window", "press down many times", "open visual",
    "type hello then scroll down and tell me what it says", "search youtube for shoes and buy the first one",
])
def test_anything_unsure_is_left_to_the_planner(said):
    assert Reflex(APPS).parse(said, SAVE) is None


def test_new_tab_is_only_a_shortcut_in_a_browser():
    assert Reflex(APPS).parse("new tab", screen("Safari")) is not None
    assert Reflex(APPS).parse("new tab", screen("Editor")) is None


def test_two_equal_controls_are_never_guessed():
    twins = screen("Mail", ("button", "Reply"), ("button", "Reply"))
    assert Reflex(APPS).parse("click reply", twins) is None


def test_a_control_in_an_app_that_is_not_open_yet_is_named_not_guessed():
    steps = Reflex(APPS).parse("open mail and click reply", SAVE)
    assert brief(steps) == [("open", "Mail"), ("click", "reply")]


def test_menu_commands_work_by_name():
    menu = [Element(0, "menuitem", "Export as PDF…")]
    assert brief(Reflex(APPS).parse("export as pdf", screen("Editor"), menu)) == [("click", "Export as PDF…")]


@pytest.mark.parametrize("spoken, keys", [
    ("command s", "cmd+s"), ("shift command d", "cmd+shift+d"), ("cmd+shift+4", "cmd+shift+4"), ("control option space", "ctrl+alt+space"),
    ("down arrow", "down"), ("command", None), ("banana", None), ("s command", None),
])
def test_keys(spoken, keys):
    assert parse_keys(spoken) == keys


def test_clean_drops_politeness_not_content():
    assert clean("Okay, could you please open Notes for me, thanks.") == "open Notes"


@pytest.mark.parametrize("said, there", [
    ("subscribe", "Unsubscribe"), ("turn on notifications", "Turn off notifications"), ("select all", "Deselect All"),
    ("invoice 1042", "Invoice 1043"), ("like", "Liked"), ("follow", "Following"), ("install", "Uninstall"),
    ("close", "Close all tabs"), ("clear", "Clear all history"), ("show sidebar", "Hide Sidebar"), ("chapter 12", "Chapter 13"),
])
def test_a_near_match_that_means_something_else_is_not_clicked(said, there):
    assert Reflex(APPS).parse(f"click {said}", screen("Editor", ("button", there))) is None


@pytest.mark.parametrize("said, there", [("save", "Save (⌘S)"), ("settings", "Settings…"), ("notificatons", "Notifications")])
def test_a_near_match_that_means_the_same_is(said, there):
    assert brief(Reflex(APPS).parse(f"click {said}", screen("Editor", ("button", there)))) == [("click", there)]


def test_go_to_prefers_the_page_when_a_page_is_open():
    page = screen("Safari", ("link", "Mail"))
    assert Reflex(APPS).parse("go to mail", Snapshot("Safari")) is None
    assert brief(Reflex(APPS).parse("go to mail", page)) == [("click", "Mail")]

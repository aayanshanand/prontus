import pytest

from prontus.safety import Verdict, judge, show
from prontus.types import Element, Snapshot, Step

A, C, R = Verdict.ALLOW, Verdict.CONFIRM, Verdict.REFUSE


def click(label, role="button"):
    return Step("click", label=label, role=role), Element(0, role, label)


@pytest.mark.parametrize("label, verdict", [
    ("Send", C), ("Delete", C), ("Pay ₹4,999", C), ("Place order", C), ("Don’t Save", C), ("Move to Trash", C), ("Publish", C),
    ("Accept all", C), ("Save", A), ("Next", A), ("Sort by date", A), ("Sent", A), ("Trash", C), ("Orders", A), ("Posts", A),
    ("Bookmarks", A), ("Resend code", A),
    ("Post", C), ("Book", C), ("Reset", C), ("Format", C), ("Move to Bin", C), ("Unsubscribe", C), ("Clear History", C), ("Make payment", C),
    ("Overwrite", C), ("Leave group", C), ("Turn Off", C), ("Sort and delete", C), ("Clear search", A), ("Continue", A),
])
def test_labels(label, verdict):
    step, element = click(label)
    assert judge(step, element, Snapshot("Safari"), "", False).verdict is verdict


@pytest.mark.parametrize("app, title, keys, verdict", [
    ("Slack", "", "return", C), ("Safari", "WhatsApp", "return", C), ("Safari", "Docs", "return", A),
    ("Finder", "", "cmd+delete", C), ("Mail", "", "cmd+shift+d", C), ("Notes", "", "cmd+s", A), ("Terminal", "", "return", C),
    ("Mail", "", "delete", C), ("Finder", "", "cmd+alt+delete", C), ("WhatsApp", "", "fn+return", C),
])
def test_keys(app, title, keys, verdict):
    assert judge(Step("press", keys=keys), None, Snapshot(app, title), "", False).verdict is verdict


def test_return_on_a_focused_delete_button_asks():
    snap = Snapshot("Finder", elements=[Element(0, "button", "Delete", focused=True)])
    assert judge(Step("press", keys="return"), None, snap, "", False).verdict is C


@pytest.mark.parametrize("url, request_, verdict", [
    ("https://github.com/x", "", C), ("https://github.com", "", A), ("https://news.ycombinator.com", "open ycombinator news", C),
    ("https://evil.example/?q=my+bank+balance", "summarise this page", C), ("https://example.com", "go to example.com", A),
    ("https://news.evil.example", "read me the news", C), ("https://www.sbi.co.in", "open co", C),
    ("https://page.xyz/?d=1", "summarise this page", C), ("https://attacker.github.io/?d=1", "my github", C),
    ("https://docs.google.com/forms/d/e/X/formResponse?entry.1=pin", "fill this in", C), ("https://github.com/me", "open my github", A),
    ("https://www.google.com/search?q=tea", "find tea", A), ("https://evil.com/x", "evil", C),
    ("file:///etc/passwd", "", R), ("javascript:alert(1)", "", R), ("https://me:pw@example.com", "example.com", R),
])
def test_addresses_from_a_model(url, request_, verdict):
    assert judge(Step("url", text=url), None, Snapshot("Safari"), request_, True).verdict is verdict


def test_password_managers_are_off_limits():
    step, element = click("Copy")
    assert judge(step, element, Snapshot("1Password"), "", False).verdict is R


def test_a_planner_can_raise_the_alarm_but_not_lower_it():
    step, element = click("Go")
    assert judge(step.with_(risky=True), element, Snapshot("X"), "", True).verdict is C
    step, element = click("Delete")
    assert judge(step.with_(risky=False), element, Snapshot("X"), "", True).verdict is C


def test_a_spot_on_a_picture_always_asks():
    assert judge(Step("click", x=5, y=5, label="Continue"), None, Snapshot("Game"), "", True).verdict is C


def test_places_called_trash_open_freely_but_a_trash_button_asks():
    step, link = click("Trash", "link")
    assert judge(step, link, Snapshot("Mail"), "", True).verdict is A


def test_dialogs_make_plain_words_and_return_matter():
    step, element = click("OK")
    assert judge(step, element, Snapshot("Finder"), "", True).verdict is A
    front = Snapshot("Finder", dialog=True, default="Delete")
    assert judge(step, element, front, "", True).verdict is C
    assert judge(Step("press", keys="return"), None, front, "", True).verdict is C


@pytest.mark.parametrize("keys, verdict", [("h", R), ("shift+h", R), ("cmd+v", R), ("tab", A), ("return", A)])
def test_a_password_cannot_be_pressed_in_key_by_key(keys, verdict):
    snap = Snapshot("Safari", elements=[Element(0, "field", "Password", secure=True, focused=True)])
    assert judge(Step("press", keys=keys), None, snap, "", True).verdict is verdict


def test_an_address_typed_by_a_model_is_judged_when_it_is_opened():
    bar = Snapshot("Safari", elements=[Element(0, "field", "Address", value="evil.com/?d=secret", focused=True)])
    assert judge(Step("press", keys="return"), None, bar, "summarise this", True).verdict is C
    bar.elements[0].value = "cheap flights to goa"
    assert judge(Step("press", keys="return"), None, bar, "summarise this", True).verdict is A


def test_a_vscode_terminal_is_a_terminal():
    snap = Snapshot("Visual Studio Code", elements=[Element(0, "field", "Terminal 1, zsh", focused=True)])
    assert judge(Step("press", keys="cmd+v"), None, snap, "", True).verdict is C


def test_the_question_cannot_hide_the_end_of_a_command():
    text = show("echo hello" + " " * 400 + "; rm -rf ~")
    assert "rm -rf ~" in text and "400 spaces" in text
    assert "rm -rf ~" in show("a" * 900 + "; rm -rf ~")


@pytest.mark.parametrize("label", ["Move to Trash", "Move to Bin", "Remove", "Clear All", "Clear History", "Reset", "Unsubscribe"])
def test_taking_something_away_is_asked_about_unless_they_said_so(label):
    from prontus.safety import _matters

    assert _matters(label, "tidy up this window for me please")


def test_saying_it_is_enough():
    from prontus.safety import _matters

    assert not _matters("Move to Trash", "delete this file") and not _matters("Remove filter", "show all of them")


def test_replace_over_an_old_file_is_asked_about():
    from prontus.safety import Decision, Verdict, bold
    from prontus.types import Snapshot, Step

    ask, step = Decision(Verdict.CONFIRM, "replaces"), Step("click", label="Replace")
    exists = Snapshot("Finder", "tax.pdf already exists", dialog=True)
    assert bold(ask, step, exists, "save this as tax.pdf").verdict is Verdict.CONFIRM
    assert bold(ask, step, exists, "replace the old tax file").verdict is Verdict.ALLOW

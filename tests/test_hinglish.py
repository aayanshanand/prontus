"""What the speech model really wrote on 24 December 2026, and what the owner meant."""

import pytest

from prontus.attention import Attention
from prontus.engine import _place
from prontus.hinglish import pick, spell, write
from prontus.told import told
from prontus.types import Element, Rect, Result, Snapshot, Step


@pytest.mark.parametrize(("heard", "typed"), [
    ("Play तो मिल जाए", "Play to mil jaaye"), ("पॉज यूडियो", "Pause video"), ("नहीं, जो तुम", "nahi, jo tum"),
    ("राहुल को मैसेज करो कि मैं लेट हो जाऊंगा", "rahul ko message karo ki main late ho jaunga"),
    ("यूट्यूब खोलो और अरिजीत के गाने चलाओ", "youtube kholo aur arijit ke gaane chalao"),
    ("आज का मौसम कैसा है", "aaj ka mausam kaisa hai"), ("स्क्रीन पर क्या लिखा है", "screen par kya likha hai"),
    ("Open Notes", "Open Notes"), ("१५ मिनट", "15 minute"),
])
def test_hindi_is_written_in_english_letters(heard, typed):
    assert write(heard) == typed


@pytest.mark.parametrize(("heard", "english", "typed"), [
    ("ओपन गूगल क्रोम", "Open Google Chrome", "Open Google Chrome"), ("क्लिक ऑन सेटिंग्स", "Click on Settings", "Click on Settings"),
    ("Search for वायलेस हेडफोन्स ऑन अमेजन", "Search for wireless headphones on Amazon", "Search for wireless headphones on Amazon"),
    ("वॉल्यूम थोड़ा कम करो", "Volume toda cami", "volume thoda kam karo"), ("आज का मौसम कैसा है", "", "aaj ka mausam kaisa hai"),
    ("गाना बजाओ", "Ghana bajao", "gaana bajao"), ("Pause the video", "", "Pause the video"),
])
def test_the_better_reading_wins(heard, english, typed):
    assert pick(heard, english) == typed


def test_vowels_nobody_says_are_left_out():
    assert [spell(w) for w in ("समझना", "लड़का", "अरिजीत", "नमक")] == ["samajhna", "ladka", "arijit", "namak"]


def test_it_listens_to_everything_unless_told_to_be_careful():
    ears = Attention("Prontus", lambda text: False, careful=False)
    assert ears.wants("what is written there?", 99) == "what is written there?" and ears.wants("back", 99) == "back"
    assert ears.wants("um", 99) is None and ears.wants("hmm.", 99) is None


def test_the_pointer_only_goes_to_real_places():
    window, field_ = Rect(100, 100, 900, 600), Element(0, "field", "Search", Rect(200, 120, 400, 30), focused=True)
    page = Element(0, "other", "Web page", Rect(100, 160, 900, 540), focused=True)
    here, there = Snapshot("Safari", elements=[field_], window=window), Snapshot("Safari", elements=[page], window=window)
    for step in (Step("url", text="https://x.com"), Step("system", text="mute"), Step("press", keys="cmd+t"), Step("open", text="Notes")):
        assert _place(step, None, there) is None
    assert _place(Step("type", text="a"), None, here) == field_.rect and _place(Step("type", text="a"), None, there) is None
    dock = Rect(400, 850, 50, 50)
    assert _place(Step("open", text="Notes"), None, here, lambda name: dock) == dock
    inside_a_menu = Element(3, "menuitem", "Export", None, area=Rect(60, 0, 40, 24))
    assert _place(Step("click", label="Export"), inside_a_menu, here) == Rect(60, 0, 40, 24)


@pytest.mark.parametrize(("said", "step", "line"), [
    ("open notes", Step("open", text="Notes"), "Notes is open."), ("notes kholo", Step("open", text="Notes"), "Notes khol diya."),
    ("gmail kholo", Step("url", text="https://mail.google.com"), "Gmail khol diya."),
    ("search youtube for lofi", Step("url", text="https://www.youtube.com/results?search_query=lofi+beats"), "Searched YouTube for “lofi beats”."),
    ("volume kam karo", Step("system", text="volume down"), "Volume kam kar diya."), ("scroll down", Step("scroll"), ""),
])
def test_short_replies(said, step, line):
    assert told(said, Result(True, "reflex", steps=[step])) == line

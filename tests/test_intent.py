"""Stop, no, yes and "don't", the ways people really say them."""

import pytest

from prontus.hindi import negated, refused, to_english
from prontus.hinglish import pick
from prontus.intent import is_no, is_stop, is_yes
from prontus.reflex import Reflex
from prontus.types import Element, Snapshot


@pytest.mark.parametrize("said", ["stop", "please stop", "stop please", "arre ruko", "ruko ruko", "ruk ja", "ruk jao", "abort", "wait", "bas", "bas karo", "band karo", "रुको", "ok stop it now", "cancel that"])
def test_stops(said):
    assert is_stop(said)


@pytest.mark.parametrize("said", ["stop the video", "play", "wait for the page and click Save", "cancel my subscription", "music band karo", "chrome band karo", "ok", "please", "no"])
def test_not_stops(said):
    assert not is_stop(said)


def test_yes_and_no():
    assert all(is_no(t) for t in ("no", "no no", "mat bhejo", "don't send it", "nahi yaar", "नहीं", "cancel", "yes no wait no"))
    assert all(is_yes(t) for t in ("yes", "haan karo", "sure", "ok do it", "yes please", "bhej do", "हाँ"))
    assert not is_yes("yesterday") and not is_no("open notes") and not is_yes("open notes")


@pytest.mark.parametrize("said", ["chrome na kholo", "notes na kholna", "क्रोम ना खोलो", "notes band na karo", "mute na karo", "chrome mat kholo"])
def test_na_before_a_verb_means_do_not(said):
    assert to_english(said, ["Google Chrome", "Notes"]) is None and refused(said)


@pytest.mark.parametrize(("said", "does"), [("notes kholo na", "open notes"), ("volume kam karo na", "volume down")])
def test_na_at_the_end_is_only_polite(said, does):
    assert to_english(said, ["Notes"]) == does


@pytest.mark.parametrize("said", ["don't open Chrome, open Safari", "don't mute it, lower the volume", "never mind, open notes", "never mind open notes"])
def test_the_rest_after_a_do_not_is_kept(said):
    assert not refused(said)


def test_plain_refusals_still_work():
    assert refused("no, don't send it") and refused("don't open Chrome") and negated("chalana mat")


@pytest.mark.parametrize("said", ["ok", "yes", "next", "done"])
def test_small_words_do_not_press_buttons(said):
    screen = Snapshot("App", elements=[Element(0, "button", "OK"), Element(1, "button", "Yes"), Element(2, "button", "Next"), Element(3, "button", "Done")])
    assert Reflex([]).parse(said, screen) is None


@pytest.mark.parametrize(("heard", "english"), [("डोंट सेंड इट", "Send it"), ("टर्न ऑफ वाईफाई", "Turn on Wifi"), ("अनम्यूट", "Mute")])
def test_a_reading_that_turns_the_meaning_round_is_refused(heard, english):
    assert pick(heard, english) != english


def test_close_tab_as_it_was_heard():
    assert pick("क्लोज डैब", "") == "Close tab"

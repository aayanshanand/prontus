"""Pauses, additions, corrections and nods, in English, Hindi and both mixed."""

import time

import pytest

from prontus.turn import Turn, does, settled, sort, trails_off, worth_holding

TASK = "fill in the form with my details"
SAID = {
    Turn.NOISE: ["umm", "uh, hmm", "hmm..."],
    Turn.NOD: ["ok", "haan theek hai", "yeah go on", "accha", "perfect, thank you", "carry on"],
    Turn.HOLD: ["wait", "wait a second", "ruko", "ek minute", "ruko zara", "hold on", "no wait", "arre ruko", "one sec"],
    Turn.CHANGE: ["no, the second one", "nahi, dusra wala", "not that field", "actually use my work email", "galat, upar wala", "no no the blue button", "sorry I meant the last name", "don't fill the phone number"],
    Turn.MORE: ["and add my phone number", "with my resume", "also tick the box", "aur neeche wala bhi", "in capital letters", "for tomorrow at five", "make it short", "the last one too", "uske baad submit kar do", "mere resume ke saath"],
    Turn.NEXT: ["open notes", "play some music on youtube", "remind me at five to call mom", "gmail kholo", "draw a boat in notes", "Ravi ko message bhejo", "umm open the calendar"],
    Turn.REPLACE: ["leave it, open notes", "forget it and play some music", "chhodo, gmail kholo", "never mind just close it"],
    Turn.SAME: ["fill the form with my details", "Fill in the form with my details."],
    Turn.CHAT: ["she was at the office yesterday", "main khana kha raha hoon", "that was a good film", "what is this field"],
}


@pytest.mark.parametrize(("turn", "text"), [(t, s) for t, all_of in SAID.items() for s in all_of])
def test_what_it_is_while_something_runs(turn, text):
    assert sort(text, TASK)[0] is turn


def test_the_part_that_matters_is_kept():
    assert sort("forget it, umm, open notes", TASK) == (Turn.REPLACE, "open notes")


@pytest.mark.parametrize("text", ["no not that", "wait", "nahi yeh nahi", "actually", "don't", "ruko", "stop", "leave it", "arre nahi"])
def test_a_few_words_are_enough_to_stand_still(text):
    assert worth_holding(text)


@pytest.mark.parametrize("text", ["no problem", "notes kholo", "and the phone number", "ok", "northern lights", "nobody"])
def test_and_these_do_not_stop_anything(text):
    assert not worth_holding(text)


@pytest.mark.parametrize("text", ["open the umm", "send it to", "Ravi ko bhejo aur woh", "I want a, like", "so", "search for the..."])
def test_a_thinking_pause_is_not_the_end(text):
    from prontus.listen import unfinished

    assert trails_off(text) or unfinished(text)


@pytest.mark.parametrize(("said", "meant"), [
    ("Open Chrome, no no, Safari", "Open Safari"), ("remind me at 5 no wait 6 to call mom", "remind me at 6 to call mom"), ("set a timer for 5 minutes, no sorry, 10 minutes", "set a timer for 10 minutes"),
    ("send it to Ravi, I mean Rahul", "send it to Rahul"), ("open notes scratch that open calendar", "Open calendar"), ("Ravi ko nahi nahi Rahul ko mail bhejo", "Rahul ko mail bhejo"),
    ("umm open uh notes", "open notes"), ("type no no no", "type no no no"), ("play no wait by the band", "play no wait by the band"), ("book it for monday, no actually, tuesday", "book it for tuesday"), ("open mail", "open mail")])
def test_only_the_corrected_version_counts(said, meant):
    assert settled(said, ("Chrome", "Safari", "Notes")) == meant


def test_doing_and_asking_are_told_apart():
    assert all(map(does, ["open notes", "please fill this form", "can you click on submit", "YouTube pe gaana chalao", "isko band kar do"]))
    assert not any(map(does, ["what is on my screen", "how do I export this", "kya likha hai yahan", "tell me about this page", "nice weather"]))


def test_it_is_quick_enough_for_every_word():
    began = time.perf_counter()
    for _ in range(200):
        sort("and then also put my phone number in the second field please", TASK), worth_holding("and then also"), settled("open notes")
    assert (time.perf_counter() - began) / 200 < 0.001

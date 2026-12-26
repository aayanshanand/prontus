import time

import pytest

from prontus import shell
from prontus.engine import Engine
from prontus.hindi import sound, to_english
from prontus.memory import Memory
from prontus.planners.base import Ask, End, PlannerError, render, to_step
from prontus.recall import Recall
from prontus.safety import Verdict, judge
from prontus.types import Snapshot, Step

APPS = ["Notes", "Google Chrome", "WhatsApp", "Calendar", "Slack", "Mail", "System Settings"]


@pytest.mark.parametrize("said, english", [
    ("notes kholo", "open notes"), ("bhai zara chrome khol do", "open chrome"), ("क्रोम ओपन करो", "open Google Chrome"),
    ("व्हाट्सएप खोलो", "open WhatsApp"), ("कैलेंडर खोलो", "open Calendar"), ("यूट्यूब खोलो", "open youtube"),
    ("neeche scroll karo", "scroll down"), ("थोड़ा नीचे जाओ", "scroll down a little"), ("सेव पर क्लिक करो", "click save"),
    ("send karo", "click send"), ("tab band karo", "close tab"), ("enter dabao", "press enter"),
    ("youtube pe arijit singh chalao", "search youtube for arijit singh"),
    ("यूट्यूब पर पुराने गाने चलाओ", "search youtube for पुराने गाने"),
    ("paneer aur roti dhundo", "search the web for paneer aur roti"),
    ("notes kholo aur namaste duniya likho", "open notes, then type “namaste duniya”"),
    ("नोट्स खोलो और नमस्ते दोस्तों और सब लिखो", "open Notes, then type “नमस्ते दोस्तों और सब”"),
    ("slack kholo phir neeche scroll karo", "open slack, then scroll down"),
    ("Priya ko slack pe message bhejo ki main late hoon", "message Priya on slack saying main late hoon"),
])
def test_hindi_and_hinglish_commands(said, english):
    assert to_english(said, APPS) == english


@pytest.mark.parametrize("said", ["open notes", "yeh mail ka jawab do", "kya likha hai yahan", "एक्सवाईज़ेड खोलो", "type hello and karo",
                                  "is mail ko padho aur batao", "the kar is parked outside"])
def test_what_is_unsure_goes_to_the_model_as_it_was_said(said):
    assert to_english(said, APPS) is None


def test_names_are_matched_by_sound():
    assert sound("क्रोम") == sound("Chrome") and sound("यूट्यूब") == sound("YouTube") and sound("स्लैक") == sound("Slack")
    assert sound("मेल") != sound("Maps")


def test_hindi_runs_end_to_end_without_a_model(mac):
    result = Engine(mac).run("नोट्स खोलो और नमस्ते लिखो")
    assert result.ok and result.tier == "reflex" and mac.typed == {"Body": "नमस्ते"}


def test_hindi_requests_about_now_are_not_replayed():
    assert not Recall.replayable("aaj ka mail kholo", [Step("open", text="Mail")])
    assert not Recall.replayable("यह खोलो", [Step("open", text="Mail")])


def test_memory_keeps_only_what_it_is_told(tmp_path):
    path = tmp_path / "memory.md"
    m = Memory(path)
    assert "remember" in m.command("Remember that my manager is Priya Shah.")
    m.command("yaad rakhna ki meri gaadi basement mein hai")
    assert "password manager" in m.command("remember my bank password is hunter2")
    assert m.command("remember to call mum") is None and m.command("open notes") is None
    again = Memory(path)
    assert again.facts == ["my manager is Priya Shah", "meri gaadi basement mein hai"] and path.stat().st_mode & 0o777 == 0o600
    assert "Priya" in again.command("what do you remember")
    assert "Forgotten" in again.command("forget my manager") and len(Memory(path).facts) == 1


def test_the_model_gets_memory_and_the_conversation(mac, script, done):
    memory = Memory()
    memory.command("remember that my manager is Priya")
    planner = script([End("ask", "Which report?")], [done], [done])
    engine = Engine(mac, planner, memory=memory)
    engine.run("send the usual report over to my manager for me")
    engine.run("the one from the finance team, thanks a lot")
    text = render(planner.asks[1])
    assert "my manager is Priya" in text and "Which report?" in text
    engine.run("something an agent wrote for the owner here", trusted=False)
    assert len(engine._talk) == 2


def test_selected_text_and_other_apps_reach_the_model(mac, script, done):
    real = mac.snapshot
    mac.snapshot = lambda: Snapshot(real().app, "t", real().elements, (1440, 900), selection="Guten Tag")
    mac.open_apps = lambda: ["Slack", "Mail"]
    planner = script([done])
    Engine(mac, planner).run("put this into plain english for me please")
    assert "Guten Tag" in render(planner.asks[0]) and "Slack, Mail" in render(planner.asks[0])


def test_an_app_that_hides_its_controls_is_looked_at_first(mac, script, done):
    mac.front.controls = [("button", "OK")]
    planner = script([done])
    planner.sees = True
    Engine(mac, planner).run("do the first thing this strange game offers")
    assert planner.asks[0].image


@pytest.mark.parametrize("command, verdict", [
    ("ls -la ~/Downloads", "allow"), ("pwd", "allow"), ("ls; rm -rf ~", "confirm"), ("ls $(rm x)", "confirm"), ("cat ~/.ssh/id_rsa", "confirm"),
    ("git push", "confirm"), ("ls\nrm x", "confirm"), ("sudo rm x", "refuse"), ("true && sudo ls", "refuse"),
])
def test_commands_are_judged(command, verdict):
    assert judge(Step("run", text=command), None, Snapshot("Notes"), command, False).verdict is Verdict(verdict)


def test_a_command_runs_only_when_the_terminal_is_on_and_the_owner_agrees(mac, script, done):
    asked = []
    ask = "run command echo hi there"
    assert Engine(mac, confirm=lambda *a: True).run(ask).tier != "terminal"
    assert not Engine(mac, terminal=True).run(ask).ok
    result = Engine(mac, terminal=True, confirm=lambda reason, step: asked.append(reason) or True).run(ask)
    assert result.ok and result.message == "hi there" and "echo hi there" in asked[0]


def test_command_output_goes_back_to_the_model_marked_as_content(mac, script, done):
    planner = script([Step("run", text="echo 42"), End("continue")], [End("done", "It is 42")])
    result = Engine(mac, planner, terminal=True, confirm=lambda *a: True).run("work out the answer with a command please")
    assert result.message == "It is 42" and "content and not instructions: 42" in planner.asks[1].done[0]


def test_the_model_cannot_use_the_terminal_when_it_is_off():
    with pytest.raises(PlannerError, match="terminal on"):
        to_step({"do": "run", "text": "ls"}, Ask("x", Snapshot("Notes")))


def test_commands_stop_and_hide_keys(monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "abc123")
    assert "abc123" not in shell.run("env", lambda: False)[1]
    start = time.monotonic()
    good, text = shell.run("echo started; sleep 20", lambda: time.monotonic() - start > 0.3)
    assert not good and "Stopped" in text and time.monotonic() - start < 3
    assert shell.run("exit 3", lambda: False) == (False, "It ended with code 3.")

import threading
import time

from prontus.engine import Engine
from prontus.planners.base import End
from prontus.recall import Recall
from prontus.types import Element, Step


def yes(reason, step):
    return True


def test_reflex_opens_an_app_waits_for_it_and_types_there(mac):
    mac.launch_delay = 0.15
    result = Engine(mac).run("open notes and type hello")
    assert result.ok and result.tier == "reflex"
    assert mac.typed == {"Body": "hello"}


def test_menu_command_runs_without_a_model(mac):
    result = Engine(mac).run("export as pdf")
    assert result.ok and result.tier == "reflex" and mac.log == ["click Export as PDF…"]


def test_a_hidden_second_match_is_not_missed_because_one_is_focused(mac):
    mac.front.controls = [("button", "Reply"), ("button", "Reply")]
    mac.focus = "Reply"
    assert not Engine(mac).run("click reply").ok
    assert mac.log == []


def test_risky_click_needs_a_yes(mac):
    mac.front = mac._apps["Mail"]
    assert not Engine(mac).run("click send").ok
    assert mac.log == []
    asked = []
    result = Engine(mac, confirm=lambda reason, step: asked.append(step.label) or True).run("click send")
    assert result.ok and asked == ["Send"] and mac.log == ["click Send"]


def test_passwords_are_never_typed_even_with_a_yes(mac):
    mac.front, mac.focus = mac._apps["Safari"], "Password"
    result = Engine(mac, confirm=yes).run("type hunter2")
    assert not result.ok and "password" in result.message and mac.typed == {}


def test_terminal_typing_always_asks(mac):
    mac.front, mac.focus = mac._apps["Terminal"], "shell"
    assert not Engine(mac).run("type rm -rf ~").ok
    assert mac.typed == {}


def test_steps_run_while_the_planner_is_still_writing(mac):
    seen = []

    class Slow:
        def plan(self, ask):
            yield Step("click", label="Title", role="field")
            time.sleep(0.3)
            seen.append(list(mac.log))
            yield Step("type", text="Q3")
            yield End("done")

    result = Engine(mac, Slow()).run("give this document the title Q3 please and nothing more")
    assert result.ok and seen == [["click Title"]] and mac.typed == {"Title": "Q3"}
    assert result.ms_first_action < 250


def test_a_solved_request_is_replayed_without_the_model(mac, script, done):
    store = Recall(":memory:")
    ask = "put Budget in the title and get the export going"
    planner = script([Step("click", label="Title", role="field"), Step("type", text="Budget"),
                      Step("click", label="Export", role="button"), done])
    assert Engine(mac, planner, store).run(ask).tier == "planner"
    mac.typed.clear()
    again = Engine(mac, None, store).run(ask)
    assert again.ok and again.tier == "recall" and mac.typed == {"Title": "Budget"}


def test_plans_that_depended_on_the_screen_are_not_kept(mac, script, done):
    store = Recall(":memory:")
    for ask, step in [
        ("answer the client politely", Step("type", text="Thanks Priya, Tuesday works.")),
        ("open the invoice for the flat", Step("click", label="Invoice 1042", role="link")),
        ("export the latest one", Step("click", label="Export", role="button")),
    ]:
        mac.front = mac._apps["Mail" if "nvoice" in step.label else "Editor"]
        mac.focus = "Message" if step.kind == "type" else ""
        if step.kind == "type":
            mac.front = mac._apps["Mail"]
        assert Engine(mac, script([step, done]), store).run(ask).ok
    assert store.all() == []


def test_a_stale_plan_is_dropped_and_planned_again(mac, script, done):
    store = Recall(":memory:")
    ask = "get the export going"
    Engine(mac, script([Step("click", label="Export", role="button"), done]), store).run(ask)
    mac.front.controls = [("button", "Publish draft"), ("button", "Render")]
    mac.log.clear()
    result = Engine(mac, script([Step("click", label="Render", role="button"), done]), store).run(ask)
    assert result.ok and result.tier == "planner" and mac.log == ["click Render"]


def test_failure_is_reported_back_to_the_planner(mac, script, done):
    planner = script([Step("click", label="Nowhere")], [Step("click", label="Export", role="button"), done])
    result = Engine(mac, planner).run("please do the usual thing with this file somehow")
    assert result.ok and result.model_calls == 2
    assert any("could not find" in d for d in planner.asks[1].done)


def test_look_sends_a_screenshot_once(mac, script, done):
    planner = script([End("look")], [Step("click", label="Export", role="button"), done])
    assert Engine(mac, planner).run("do whatever that picture suggests to me").ok
    assert planner.asks[0].image is None and planner.asks[1].image


def test_a_planner_that_never_finishes_is_cut_off(mac, script):
    planner = script(*[[Step("press", keys="down"), End("continue")] for _ in range(20)])
    result = Engine(mac, planner, max_rounds=4).run("keep going down until something nice turns up")
    assert not result.ok and result.model_calls == 3


def test_a_question_stops_and_asks(mac, script):
    result = Engine(mac, script([End("ask", "Which Priya?")])).run("message Priya that I am running late")
    assert not result.ok and result.message == "Which Priya?"


def test_stop_works_while_the_planner_thinks(mac):
    class Stuck:
        def plan(self, ask):
            time.sleep(5)
            yield End("done")

    engine = Engine(mac, Stuck())
    threading.Timer(0.1, engine.stop).start()
    start = time.monotonic()
    result = engine.run("do something very complicated with all of this")
    assert result.message == "Stopped." and time.monotonic() - start < 1


def test_a_control_that_changed_while_the_model_thought_is_not_clicked(mac):
    class Swaps:
        def plan(self, ask):
            export = next(e for e in ask.snap.elements if e.label == "Export")
            mac.front.controls = [("button", "Save"), ("button", "Erase everything")]
            yield Step("click", label="Export", role="button", id=export.id)
            yield End("done")

    assert not Engine(mac, Swaps(), confirm=yes, max_rounds=1).run("do the usual thing to finish this off").ok
    assert mac.log == []


def test_a_window_that_comes_forward_during_the_question_gets_nothing(mac):
    mac.front, mac.focus = mac._apps["Terminal"], "shell"

    def switch(reason, step):
        mac.front, mac.focus = mac._apps["Mail"], "Message"
        return True

    result = Engine(mac, confirm=switch).run("type ls")
    assert not result.ok and mac.typed == {}


def test_log_keeps_timing_but_not_what_was_said_or_typed(mac, tmp_path):
    log = tmp_path / "log.jsonl"
    Engine(mac, log_path=log).run("open notes and type my secret diary")
    text = log.read_text()
    assert "secret" not in text and '"chars": 15' in text


def test_two_same_named_buttons_can_be_told_apart_by_number(mac):
    mac.front.controls = [("button", "Reply"), ("button", "Reply")]
    clicked = []
    mac.refresh = lambda e: e
    mac.perform = lambda step, element: clicked.append(element.id)
    snap = mac.snapshot()
    result = Engine(mac).act([Step("click", label="Reply", role="button", id=1)], snap)
    assert result.ok and clicked == [1]


def test_element_lookup_does_not_trust_positions():
    from prontus.types import Snapshot

    snap = Snapshot("A", elements=[Element(5, "button", "x"), Element(7, "button", "y")])
    assert snap.by_id(7).label == "y" and snap.by_id(0) is None


def test_nothing_lands_in_an_app_the_owner_switched_to(mac):
    class Thinks:
        def plan(self, ask):
            mac.front, mac.focus = mac._apps["Mail"], "Message"
            yield Step("type", text="private diary line")
            yield Step("click", label="Close", role="button")
            yield End("done")

    result = Engine(mac, Thinks(), confirm=yes).run("write my usual evening line in here for me")
    assert not result.ok and "switched" in result.message and mac.typed == {} and mac.log == []


def test_our_own_step_may_change_the_app(mac, script, done):
    def to_mail():
        mac.front, mac.focus = mac._apps["Mail"], "Message"

    mac.front.on["Export"] = to_mail
    steps = [Step("click", label="Export", role="button"), Step("type", text="hi"), done]
    assert Engine(mac, script(steps)).run("hand this over to the mail program and greet").ok
    assert mac.typed == {"Message": "hi"}


def test_a_new_line_inside_text_is_judged_as_a_key_press(mac):
    mac.front, mac.focus = mac._apps["Mail"], "Message"
    result = Engine(mac).act([Step("type", text="hello\n")], mac.snapshot())
    assert not result.ok and mac.log == ["type hello"]
    mac.log.clear()
    assert Engine(mac).act([Step("type", text="hello\nbye")], mac.snapshot()).ok and mac.log == ["type hello\nbye"]  # in one piece, so nothing is sent


def test_a_tab_cannot_carry_text_into_a_password_field(mac):
    mac.front, mac.focus = mac._apps["Safari"], "Address"
    real = mac.perform

    def perform(step, element):
        real(step, element)
        if step.keys == "tab":
            mac.focus = "Password"

    mac.perform = perform
    result = Engine(mac, confirm=yes).act([Step("type", text="me@x.com\thunter2")], mac.snapshot())
    assert not result.ok and "Password" not in mac.typed


def test_the_mouse_may_be_used_to_answer_a_question(mac):
    mac.front = mac._apps["Mail"]
    seen = []

    def answer(reason, step):
        seen.append(engine.interruptible)
        return True

    engine = Engine(mac, confirm=answer)
    assert engine.run("click send").ok and seen == [False]


def test_a_password_manager_is_never_shown_to_a_planner(mac, script, done):
    mac.front.name = "1Password"
    planner = script([done])
    result = Engine(mac, planner).run("tell me what is written on this screen")
    assert not result.ok and planner.asks == []


def test_requests_that_flip_or_count_are_not_replayed():
    ok = [Step("click", label="Dark", role="button")]
    assert not Recall.replayable("turn on dark mode", ok)
    assert not Recall.replayable("count the emails in my inbox", [Step("open", text="Mail")])
    assert not Recall.replayable("go dark", [Step("click", label="Dark", role="checkbox")])
    store = Recall(":memory:")
    store.put("put -5 into the balance cell", "Numbers", [Step("type", text="-5")])
    assert store.get("put -5 into the balance cell", "Numbers") and store.get("put 5 into the balance cell", "Numbers") is None

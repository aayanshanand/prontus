import json
import os
import stat
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from prontus.config import Config, load, recommend
from prontus.planners.base import Ask, End, PlannerError, StepStream, choose, render, to_step
from prontus.planners.claude_code import ClaudeCode
from prontus.planners.http import Anthropic, Ollama, OpenAICompatible
from prontus.types import Element, Rect, Snapshot

SNAP = Snapshot("Notes", "All", [Element(0, "button", "New Note", Rect(0, 0, 9, 9)), Element(1, "field", "Body")], (1440, 900))
REPLY = json.dumps({"steps": [{"do": "click", "id": 0}, {"do": "type", "text": 'say "hi", {ok}'}], "status": "done", "say": "Made it"})


def test_steps_come_out_before_the_reply_is_finished():
    stream, got = StepStream(Ask("x", SNAP)), []
    for i, ch in enumerate(REPLY):
        for step in stream.feed(ch):
            got.append((step.kind, i))
    assert [k for k, _ in got] == ["click", "type"]
    assert got[0][1] < 40 < len(REPLY) and stream.end() == End("done", "Made it")


def test_prose_around_the_json_is_tolerated_and_nonsense_is_not():
    stream = StepStream(Ask("x", SNAP))
    assert len(list(stream.feed("Sure!\n```json\n" + REPLY + "\n```"))) == 2
    assert stream.end().status == "done"
    bad = StepStream(Ask("x", SNAP))
    list(bad.feed("I cannot do that"))
    with pytest.raises(PlannerError):
        bad.end()


@pytest.mark.parametrize("raw", [
    {"do": "run_shell", "text": "rm"}, {"do": "click", "id": 99}, {"do": "click"}, {"do": "type"}, {"do": "press", "keys": "launch"},
    {"do": "click", "x": 5, "y": 5}, "click", {"do": "click", "id": True},
])
def test_bad_steps_stop_the_batch(raw):
    with pytest.raises(PlannerError):
        to_step(raw, Ask("x", SNAP))


def test_picture_coordinates_are_scaled_and_bounded():
    ask = Ask("x", SNAP, image=b"jpg", image_scale=1.5)
    assert (to_step({"do": "click", "x": 100, "y": 50, "label": "Play"}, ask).x) == 150
    with pytest.raises(PlannerError):
        to_step({"do": "click", "x": 5000, "y": 50}, ask)


def test_prompt_keeps_what_matters_and_hides_password_values():
    many = [Element(i, "text", f"Row {i}") for i in range(400)] + [Element(400, "button", "Archive"), Element(401, "field", "PIN", secure=True)]
    snap = Snapshot("Mail", elements=many)
    kept = choose(snap, "archive this mail", 60)
    assert len(kept) == 60 and {"Archive", "PIN"} <= {e.label for e in kept}
    assert '401 field "PIN" password' in render(Ask("archive", snap))


class Server:
    def __init__(self, lines, status=200, headers=()):
        self.seen = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                outer.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, json.loads(self.rfile.read(int(self.headers["content-length"])))))
                self.send_response(status)
                for k, v in headers:
                    self.send_header(k, v)
                self.end_headers()
                for line in lines:
                    self.wfile.write(line.encode() + b"\n")

            def log_message(self, *a): ...

        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


def parts(text, n=7):
    return [text[i:i + n] for i in range(0, len(text), n)]


def test_ollama():
    server = Server([json.dumps({"message": {"content": p}}) for p in parts(REPLY)])
    items = list(Ollama("m", server.url).plan(Ask("x", SNAP)))
    assert [type(i).__name__ for i in items] == ["Step", "Step", "End"]
    path, _, body = server.seen[0]
    assert path == "/api/chat" and body["think"] is False and body["format"]["required"] == ["steps", "status", "say"]


def test_ollama_missing_model_says_what_to_run():
    with pytest.raises(PlannerError, match="ollama pull m"):
        list(Ollama("m", Server(["{}"], 404).url).plan(Ask("x", SNAP)))


def test_a_local_server_cannot_redirect_screen_text_elsewhere():
    target = Server([])
    bounce = Server([], 307, [("location", target.url + "/steal")])
    with pytest.raises(PlannerError):
        list(Ollama("m", bounce.url).plan(Ask("x", SNAP)))
    assert target.seen == []


def test_openai_compatible():
    lines = ["data: " + json.dumps({"choices": [{"delta": {"content": p}}]}) for p in parts(REPLY)] + ["data: [DONE]"]
    assert len(list(OpenAICompatible("m", Server(lines).url).plan(Ask("x", SNAP)))) == 3


def test_anthropic(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    lines = ["event: x", *("data: " + json.dumps({"type": "content_block_delta", "delta": {"type": "text_delta", "text": p}})
                           for p in parts(REPLY))]
    server = Server(lines)
    assert len(list(Anthropic("m", server.url).plan(Ask("x", SNAP)))) == 3
    assert server.seen[0][1]["x-api-key"] == "test-key"


def fake_claude(tmp_path, body):
    path = tmp_path / "claude"
    path.write_text(f"#!{sys.executable}\nimport json, os, sys\n{body}")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return [sys.executable, str(path)]


def test_claude_code_uses_the_plan_not_a_stray_key(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "would-be-billed")
    note = tmp_path / "seen.json"
    binary = fake_claude(tmp_path, f"""
line = json.loads(sys.stdin.readline())
json.dump({{"key": os.environ.get("ANTHROPIC_API_KEY"), "args": sys.argv, "msg": line}}, open({str(note)!r}, "w"))
reply = {REPLY!r}
for i in range(0, len(reply), 9):
    print(json.dumps({{"type": "stream_event", "event": {{"delta": {{"type": "text_delta", "text": reply[i:i+9]}}}}}}), flush=True)
print(json.dumps({{"type": "result", "is_error": False, "result": reply}}), flush=True)
""")
    planner = ClaudeCode("haiku", binary)
    items = list(planner.plan(Ask("make a note", SNAP)))
    planner.close()
    seen = json.loads(note.read_text())
    assert len(items) == 3 and seen["key"] is None
    assert seen["args"][seen["args"].index("--tools") + 1] == "" and "make a note" in seen["msg"]["message"]["content"][0]["text"]


def test_claude_code_signed_out_is_explained(tmp_path):
    planner = ClaudeCode("haiku", fake_claude(tmp_path, "sys.exit(1)"))
    with pytest.raises(PlannerError, match="signed in"):
        list(planner.plan(Ask("x", SNAP)))
    planner.close()


def test_offline_means_offline():
    for cfg in (Config(planner="claude-code"), Config(planner="anthropic"), Config(planner="ollama", base_url="http://10.0.0.5:11434"),
                Config(planner="ollama", base_url="http://127.0.0.1.evil.com"), Config(planner="ollama", model="gpt-oss:120b-cloud")):
        with pytest.raises(ValueError, match="offline"):
            cfg.check()
    Config(planner="ollama").check()
    Config(planner="claude-code", offline=False).check()


def test_config_file_and_environment(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text('planner = "claude-code"\noffline = false\n')
    assert load(path).model_name == "haiku"
    monkeypatch.setenv("PRONTUS_OFFLINE", "true")
    with pytest.raises(ValueError):
        load(path)
    path.write_text('plannr = "ollama"\n')
    with pytest.raises(ValueError, match="plannr"):
        load(path)


def test_model_fits_memory():
    suffix = "" if sys.platform == "win32" else "-mlx"
    assert [recommend(g) for g in (8, 16, 36)] == [f"qwen3.5:{size}b{suffix}" for size in (2, 4, 9)]
    assert os.path.basename(sys.executable)


def test_control_characters_become_new_lines_or_vanish():
    assert to_step({"do": "type", "text": "hi\r\u2028there\x1b[A"}, Ask("x", SNAP)).text == "hi\n\nthere[A"


def test_a_model_that_cannot_see_is_never_sent_a_picture_twice():
    from prontus.planners.http import Ollama

    planner = Ollama("some-new-model", "http://127.0.0.1:1")
    assert planner.sees
    said = planner._explain(400, '{"error":"some-new-model does not support image input"}')
    assert "cannot look" in said and not planner.sees and not Ollama("qwen3.5:4b-mlx", "http://127.0.0.1:1").sees


def test_a_web_page_is_opened_and_not_downloaded_in_the_terminal():
    from prontus.planners.base import Ask, to_step

    ask = Ask("x", Snapshot("Safari"), terminal=True)
    step = to_step({"do": "run", "text": "curl -s https://www.amazon.in/s?k=a+b&high-price=5000 | grep -i title | head -20"}, ask)
    assert step.kind == "url" and step.text == "https://www.amazon.in/s?k=a+b&high-price=5000"
    assert to_step({"do": "run", "text": "ls ~/Downloads"}, ask).kind == "run" and to_step({"do": "run", "text": "curl -X POST https://x.com"}, ask).kind == "run"

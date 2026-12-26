import json
import stat
import threading
import time
import urllib.error
import urllib.request

import pytest

from prontus.engine import Engine
from prontus.phone import Remote, make_server, pairing_key


@pytest.fixture
def phone(mac):
    remote = Remote(Engine(mac))
    server = make_server(remote, "right-key", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    def call(path, body=None, key="right-key"):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(base + path, data, {"authorization": f"Bearer {key}"})
        with urllib.request.urlopen(req, timeout=5) as res:
            return json.loads(res.read())

    call.base, call.remote = base, remote
    yield call
    server.shutdown()


def until(phone, ready):
    turn, end = -1, time.monotonic() + 4
    while time.monotonic() < end:
        state = phone.remote.state(turn, 1)
        turn = state["turn"]
        if ready(state):
            return state
    raise AssertionError(state)


def test_ask_from_the_phone(phone, mac):
    phone("/api/ask", {"text": "open notes and type hello"})
    state = until(phone, lambda s: s["lines"] and s["lines"][-1]["who"] == "mac")
    assert mac.typed == {"Body": "hello"} and state["lines"][0] == {"who": "you", "text": "open notes and type hello"}


@pytest.mark.parametrize("path, body", [("/api/state?since=-1", None), ("/api/ask", {"text": "open notes"}), ("/api/stop", {}),
                                        ("/api/answer", {"id": "x", "yes": True})])
def test_nothing_works_without_the_key(phone, mac, path, body):
    for key in ("", "wrong", "right-ke"):
        with pytest.raises(urllib.error.HTTPError) as e:
            phone(path, body, key)
        assert e.value.code == 401
    assert mac.log == []


def test_risky_step_is_approved_on_the_phone_and_only_that_one(phone, mac):
    mac.front = mac._apps["Mail"]
    phone("/api/ask", {"text": "click send"})
    question = until(phone, lambda s: s["question"])["question"]
    assert "Send" in question["what"]
    assert phone("/api/answer", {"id": "an-old-question", "yes": True}) == {"ok": False} and mac.log == []
    phone("/api/answer", {"id": question["id"], "yes": True})
    until(phone, lambda s: s["lines"][-1]["who"] == "mac")
    assert mac.log == ["click Send"]
    assert phone("/api/answer", {"id": question["id"], "yes": True}) == {"ok": False}


def test_stop_from_the_phone_counts_as_no(phone, mac):
    mac.front = mac._apps["Mail"]
    phone("/api/ask", {"text": "click send"})
    until(phone, lambda s: s["question"])
    phone("/api/stop", {})
    until(phone, lambda s: s["lines"][-1]["who"] == "problem")
    assert mac.log == []


def test_bad_bodies_are_refused(phone):
    for body in ([], {"text": ""}, {"text": 5}, {"text": "x" * 9000}):
        with pytest.raises((urllib.error.HTTPError, urllib.error.URLError)):
            phone("/api/ask", body)


def test_the_page_holds_no_key_and_only_this_mac_can_connect(phone):
    with urllib.request.urlopen(phone.base + "/") as res:
        assert b"right-key" not in res.read() and "default-src 'none'" in res.headers["content-security-policy"]
    server = make_server(phone.remote, "k", 0)
    assert server.server_address[0] == "127.0.0.1"
    server.server_close()


def test_pairing_key_is_private_and_can_be_replaced(tmp_path):
    key = pairing_key(tmp_path)
    assert len(key) > 40 and pairing_key(tmp_path) == key and pairing_key(tmp_path, renew=True) != key
    assert stat.S_IMODE((tmp_path / "phone.key").stat().st_mode) == 0o600

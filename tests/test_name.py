import pytest

from prontus.config import check_name, load, rename
from prontus.engine import Engine


@pytest.mark.parametrize("said", ["Jarvis open notes", "hey Jarvis, open notes", "JARVIS. Open notes", "open notes"])
def test_the_chosen_name_may_come_first(mac, said):
    assert Engine(mac, name="Jarvis").run(said).ok and mac.log == ["open Notes"]


def test_only_the_chosen_name_counts_and_only_as_a_whole_word(mac):
    assert not Engine(mac, name="Jarvis").run("Prontus open notes").ok
    assert Engine(mac, name="Sam").run("Sam").message == "Yes?"
    mac.front.controls = [("button", "Samples")]
    assert Engine(mac, name="Sam").run("samples").ok and mac.log == ["click Samples"]


def test_rename_keeps_the_rest_of_the_file(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('# mine\nplanner = "none"\nname = "Prontus"\n')
    rename("Bijli Rani", path)
    assert path.read_text() == '# mine\nplanner = "none"\nname = "Bijli Rani"\n' and load(path).name == "Bijli Rani"
    path.write_text('planner = "none"\n')  # a file from before names existed
    rename("बिजली", path)
    assert load(path).name == "बिजली" and load(path).planner == "none"


@pytest.mark.parametrize("bad", ["", "x", "open", "Stop it", 'a"b', "a\\nb", "x" * 30])
def test_names_that_would_break_things_are_refused(bad):
    with pytest.raises(ValueError):
        check_name(bad)

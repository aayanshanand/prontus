"""The model gets what an expert would think of, for the app or website in front, and nothing else."""

import re

import pytest

from prontus.experts import KNOW, SITES, advice, place
from prontus.reflex import parse_keys


@pytest.mark.parametrize(("title", "site"), [
    ("(3) soothing music - YouTube - Audio playing - Google Chrome - Asha", "YouTube"), ("Inbox (1,204) - someone@gmail.com - Gmail", "Gmail"),
    ("Budget 2026 - Google Sheets", "Google Sheets"), ("weather - Google Search", "Google Search"), ("Fix login by asha · Pull Request #12 · x/y · GitHub", "GitHub"),
    ("Example Domain", "Google Chrome"),
])
def test_the_website_is_known_from_the_title(title, site):
    assert place("Google Chrome", title) == site and place("Notes", title) == "Notes"


@pytest.mark.parametrize(("app", "title", "said", "has", "lacks"), [
    ("Google Chrome", "lofi - YouTube", "play the first one", "Skip Sponsored", "transcript"),
    ("Google Chrome", "Inbox - Gmail", "reply to Rahul that I will be late", "r replies", "archives"),
    ("Google Chrome", "Budget - Google Sheets", "total of column B", "=SUM", "Freeze"),
    ("Visual Studio Code", "main.py", "rename this function everywhere", "f2 renames", "debugs"),
    ("Finder", "Downloads", "clean up junk files", "Move to Trash", "right click > Rename"),
    ("Google Chrome", "बजट - Google Sheets", "chart banao", "Insert > Chart", "XLOOKUP"),
])
def test_only_what_fits_the_request(app, title, said, has, lacks):
    text = advice(app, title, said)
    assert has in text and lacks not in text and len(text) < 900


def test_no_advice_for_an_unknown_app():
    assert advice("Some App", "", "do it") == ""


def test_every_site_has_something_to_say_and_every_shortcut_exists():
    assert not {name for _, name in SITES} - set(KNOW) - {"Instagram", "Overleaf"}
    for app, text in KNOW.items():
        for keys in re.findall(r"\b(?:(?:cmd|ctrl|shift|option)\+)+[\w`/.,\\]+", text):
            assert parse_keys(keys.rstrip(".,") if len(keys.rstrip(".,").split("+")[-1]) else keys), (app, keys)

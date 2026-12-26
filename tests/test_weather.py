"""The weather without a browser and without a model."""

import json

import pytest

from prontus import engine as module
from prontus import reading, weather

RAW = json.dumps({"current_condition": [{"temp_C": "17", "FeelsLikeC": "17", "humidity": "82", "windspeedKmph": "9", "weatherDesc": [{"value": "Clear "}]}],
                  "nearest_area": [{"areaName": [{"value": "Bangalore"}]}],
                  "weather": [{"maxtempC": "27", "mintempC": "16", "hourly": [{"chanceofrain": "0", "weatherDesc": [{"value": "Sunny"}]}, {"chanceofrain": "10", "weatherDesc": [{"value": "Sunny"}]}]},
                              {"maxtempC": "28", "mintempC": "15", "hourly": [{"chanceofrain": "40", "weatherDesc": [{"value": "Light rain"}]}]}]})  # noqa: E501


@pytest.mark.parametrize("said, place, day", [
    ("what's the weather", "", 0), ("weather", "", 0), ("how is the weather today?", "", 0), ("what is the weather in Lisbon right now", "Lisbon", 0), ("weather in new york tomorrow", "new york", 1),
    ("aaj ka mausam kaisa hai", "", 0), ("kal ka mausam kaisa rahega", "", 1), ("delhi ka mausam", "delhi", 0), ("mumbai mein aaj mausam kaisa hai", "mumbai", 0), ("mausam batao", "", 0),
    ("will it rain tomorrow", "", 1), ("pune weather", "pune", 0),
])
def test_how_people_ask(said, place, day):
    assert weather.asked(said) == (place, day)


@pytest.mark.parametrize("said", ["open the weather app", "weather and news for today please", "play weather by tyler", "is it possible", "search for weather widgets", "remind me to check the weather",
                                  "write a poem about weather", "close weather", "type weather", "play stormy weather", "cpu temperature", "battery temperature", "mail ravi weather"])
def test_what_is_not_the_weather(said):
    assert weather.asked(said) is None


def test_the_answer_and_its_card():
    text, card = weather.say(weather.read(RAW), "", 0, True)
    assert text == "Bangalore mein abhi 17°C hai. Aaj 16 se 27°C, baarish ka chance 10%." and card["items"][0]["text"] == "17°C"
    assert weather.say(weather.read(RAW), "lisbon", 1, False)[0].startswith("Tomorrow in Lisbon: 15 to 28°C, light rain, 40%")


def test_short_names_for_the_two_services(monkeypatch):
    asked = []
    wiki = json.dumps({"query": {"pages": {"1": {"index": 2, "title": "B", "extract": "second"}, "2": {"index": 1, "title": "A", "extract": "first"}}}})
    monkeypatch.setattr(reading, "_get", lambda url: asked.append(url) or ((wiki if "wikipedia" in url else RAW), "application/json"))
    assert reading.fetch("wiki: people of portugal")[0] == "A: first B: second" and asked[0].endswith("gsrsearch=people+of+portugal")
    assert "17°C" in reading.fetch("weather: Lisbon")[0] and asked[1] == "https://wttr.in/Lisbon?format=j1"


def test_it_is_answered_at_once(monkeypatch):
    from test_long import mac

    monkeypatch.setattr(module, "fetch_raw", lambda url, patience: (RAW, "application/json"))
    m = mac()
    m.live = True
    result = module.Engine(m).run("aaj ka mausam kaisa hai")
    assert result.ok and "17°C" in result.message and result.card["kind"] == "facts" and result.model_calls == 0

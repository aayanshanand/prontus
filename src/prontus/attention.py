"""Decides whether words the microphone picked up were meant for us. Two people chatting nearby should cause nothing at all.

Whose voice it is, is decided before this (whose.py), if the owner wanted that. This goes by what was said and when: our name, a clear command, or an answer to a
question we asked. When in doubt it does nothing, because a missed request costs a second and a wrong one could cost more.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from rapidfuzz import fuzz

from prontus.hindi import sound

OPENED = 10.0  # seconds after the microphone was switched on in which anything said is for us
ANSWER = 12.0  # seconds in which a short reply to our own question counts
_ASKS = re.compile(
    r"(?:please |can you |could you |would you |will you |just |now |and |then |zara |bhai )*(?:open|close|launch|start|quit|scroll|click|press|type|write|"
    r"search|find|play|pause|mute|unmute|turn|set|make|create|send|reply|message|call|remind|remember|forget|show|tell me|read|summari[sz]e|translate|"
    r"save|copy|paste|delete|undo|take a|go to|go back|switch|add|book|schedule|draft|explain|what|when|where|who|how|which|is there|do i|kholo|"
    r"pause|resume)\b|(?:खोलो|लिखो|बताओ|दिखाओ|चलाओ|ओपन|पॉज|प्ले|सर्च|क्लिक|बंद करो|रोको)(?!\w)", re.I)
_HINDI_ASK = re.compile(r"(?:kholo|khol do|kardo|kar do|karo|likho|likh do|batao|bata do|dikhao|chalao|bajao|bhejo|dhundo|badhao|ghatao|lagao|padho|"
                        r"खोलो|खोल दो|करो|कर दो|लिखो|बताओ|दिखाओ|चलाओ|बजाओ|भेजो|ढूंढो|बढ़ाओ|लगाओ)(?: na| yaar| please| bhai| ना)?[.!?।]?$", re.I)
# How people talk to each other rather than to a computer.
_CHAT = re.compile(r"\b(?:he|she|they|we|us|our|you know|i think|i mean|i was|i am going|yesterday|did you|have you|are you|aren't|don't you|haha|lol|"
                   r"actually no|seriously|guys|dude|bro|mom|dad|mummy|papa|beta|haan haan|achha phir|tumne|usne|unhone|hum|humne|main ja|chal|tu|tera|"
                   r"khana|office mein|pata hai|suna tune)\b", re.I)


# Sounds people make while thinking. Only these are dropped when it listens to everything.
_FILLER = re.compile(r"(?:(?:u+h*m*|h+m+|a+h+|e+r+|mm+|the|a|and|so|हम्म|अ|आ|उम)[\s,.!?…]*)+", re.I)


class Attention:
    def __init__(self, name: str, sure: Callable[[str], bool], careful: bool = True):
        self.name, self.sure, self.careful = name, sure, careful
        self._sounds = sound(name)

    def called(self, text: str) -> str | None:
        """The request without our name, or None if our name is not in it. Close mishearings count: Prontos, Pronto."""
        words = text.split()
        size = len(self.name.split())
        for at in (0, 1, len(words) - size):  # "Prontus, open Notes", "hey Prontus ...", "open Notes, Prontus"
            piece = " ".join(words[at:at + size]).strip(" ,.!?") if 0 <= at < len(words) else ""
            if at == 1 and words[0].lower().strip(",") not in {"hey", "hi", "ok", "okay", "hello", "arre", "oye", "sun", "suno"}:
                continue
            if len(piece) > 2 and (piece.lower() == self.name.lower() or (
                    fuzz.ratio(piece.lower(), self.name.lower()) >= 80 and sound(piece)[:1] == self._sounds[:1])):
                rest = words[at + size:] if at in {0, 1} else words[:at]
                return " ".join(rest).strip(" ,.!?")
        return None

    def wants(self, text: str, opened: float, asked: float = 1e9) -> str | None:
        """What to do with these words: the request, or None to ignore them. `opened` is the time since the microphone was switched
        on, `asked` the time since we asked the owner something.

        Having just replied is no reason to listen to everything: with a song playing, each reply would let in the next line of it."""
        text = text.strip()
        if not text:
            return None
        if (request := self.called(text)) is not None:
            return request or self.name
        if not self.careful:
            return None if asked >= ANSWER and _FILLER.fullmatch(text) else text
        words = text.split()
        if _CHAT.search(text) and not self.sure(text):
            return None
        if asked < ANSWER and len(words) <= 12 or opened < OPENED and len(words) <= 30:
            return text
        if len(words) < 2:
            return None  # "back", "play" and "next" turn up in any conversation
        if self.sure(text):
            return text
        if len(words) <= 25 and (_ASKS.match(text) or _HINDI_ASK.search(text)) and not text.endswith("?"):
            return text
        return None

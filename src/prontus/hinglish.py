"""Writes speech the way people in India type it: Hindi in English letters, English words in English.

The speech model settles on one alphabet per sentence, so "Open Google Chrome" in an Indian accent can come back as
"ओपन गूगल क्रोम". When that happens the same audio is also read as English, and this module decides which reading is right.
"""

# ruff: noqa: E501, SIM905 (word lists read best as plain lines)
from __future__ import annotations

import re
from functools import lru_cache

from rapidfuzz import fuzz

from prontus.hindi import _DEVANAGARI, WORDS, sound

# Letters of languages the owner did not choose. The speech model knows forty, and now and then hears one of them.
_FOREIGN = re.compile(r"[^\x00-\u024f\u0900-\u097f\u2000-\u206f\u20a0-\u20cf]")

HINDI = {k: v for line in """
मैं main|मै main|हम hum|तुम tum|आप aap|वह woh|वो wo|हूँ hoon|हूं hoon|हैं hain|हो ho|था tha|थी thi|थे the|क्या kya|कौन kaun|कब kab|क्यों kyun|कैसे kaise|कैसा kaisa
कैसी kaisi|कितना kitna|कितने kitne|कितनी kitni|इस is|उस us|उसे use|उसको usko|अभी abhi|आज aaj|कल kal|परसों parso|बजे baje|सुबह subah|शाम shaam|रात raat|दिन din
जो jo|तो to|तू tu|भी bhi|ही hi|एक ek|दो do|तीन teen|चार chaar|पाँच paanch|पांच paanch|दस das|रहा raha|रही rahi|रहे rahe|गया gaya|गई gayi|गए gaye|गयी gayi
हुआ hua|हुई hui|होगा hoga|होगी hogi|सकता sakta|सकती sakti|सकते sakte|जाऊँगा jaunga|जाऊंगा jaunga|जाऊँगी jaungi|जाऊंगी jaungi|आऊँगा aaunga|आऊंगा aaunga|करूँगा karunga
करूंगा karunga|करूंगी karungi|करेंगे karenge|करता karta|करते karte|करती karti|किया kiya|कुछ kuch|कोई koi|बहुत bahut|अच्छा accha|अच्छी acchi|ठीक theek|हाँ haan|हां haan
लेकिन lekin|मगर magar|या ya|अगर agar|मतलब matlab|सोच soch|लोग log|वाले wale|मेरे mere|तेरा tera|तुम्हारा tumhara|आपका aapka|आपके aapke|अपना apna|अपने apne|अपनी apni|हमारा hamara
लिए liye|साथ saath|पास paas|यहाँ yahan|यहां yahan|वहाँ wahan|वहां wahan|काम kaam|घर ghar|मौसम mausam|शायरी shayari|कविता kavita|कहानी kahani|नमस्ते namaste|शुक्रिया shukriya
धन्यवाद dhanyavaad|बोलो bolo|बोल bol|सुनाओ sunao|सुनो suno|देखो dekho|देख dekh|देखना dekhna|पढ़ो padho|पढ़ padh|समझाओ samjhao|समझ samajh|हटाओ hatao|हटा hata|लगाओ lagao|लगा laga
बदलो badlo|बदल badal|भेजना bhejna|मिल mil|जाए jaaye|जाये jaaye|हमको humko|तुमसे tumse|मुझसे mujhse|सबको sabko|दूसरा doosra|दूसरी doosri|तीसरा teesra|आखिरी aakhri|पूरा poora
पूरी poori|बड़ा bada|बड़ी badi|छोटा chhota|छोटी chhoti|खाना khana|पानी paani|पैसे paise|रुपये rupaye|हिंदी hindi|हिन्दी hindi|दिल dil|प्यार pyaar|मिनट minute|घंटे ghante|घंटा ghanta
पर par|लिखा likha|लिखी likhi|करना karna|डाउनलोड download|डाउनलोड्स downloads
""".strip().splitlines() for k, v in (pair.split() for pair in line.split("|"))}
# English words the sound alone does not settle.
LOANS = {k: v for line in """
चार्ज charge|पोर्ट port|पोस्ट post|लेट late|स्टूडियो studio|वर्क work|गुड good|जॉब job|विजुअल visual
डोंट don't|डोन्ट don't|नॉट not|नो no|अनम्यूट unmute|टर्न turn|वाईफाई wifi|वाई-फाई wifi|क्लोज close|क्लोज़ close|डैब tab|फर्स्ट first|सेकंड second|कमेंट comment|सेक्शन section|नेक्स्ट next
टू to|वी v|द the|ऑन on|ऑफ off|फॉर for|इट it|माय my|व्हाट what|इज is|दिस this|दैट that|वेबसाइट website|ईमेल email|बैटरी battery|लैपटॉप laptop|मैक mac|चैट chat|कॉल call|फोटो photo|फाइल file|फ़ाइल file
""".strip().splitlines() for k, v in (pair.split() for pair in line.split("|"))}
# English words that turn up inside Hindi sentences.
ENGLISH = """open close play pause stop video audio music song search find click press tap type write read page tab window browser chrome google youtube gmail safari
finder notes note calendar mail email message whatsapp slack spotify instagram facebook twitter linkedin amazon flipkart netflix hotstar swiggy zomato chatgpt claude
terminal docker cursor download downloads folder desktop documents document file files photo photos picture camera calculator settings setting system bluetooth wifi volume
brightness screen screenshot mode dark light lock timer alarm reminder remind meeting minute minutes hour office team project report summary summarize summarise translate explain
reply send forward delete remove save copy paste undo redo select cancel submit next previous first second third last new old song songs playlist channel subscribe
comment like share link website app application install update upgrade restart shutdown sleep login logout password account profile button menu option scroll zoom refresh
reload back switch turn mute unmute speaker mic microphone headphone headphones wireless price order cart payment book booking ticket flight hotel hotels train movie
movies cricket score news weather map maps location battery charge charging internet network code coding python java github repository commit push pull test build deploy server
database api function error bug fix run command late early free busy call phone number contact list table sheet slide slides presentation pdf word excel powerpoint
friend friends birthday party office boss manager interview resume job jobs apply company salary class college school exam course lecture assignment homework please sorry
thanks thank okay hello hi bye good morning night happy problem issue help start end check show hide full small big half double time date today tomorrow monday tuesday
wednesday thursday friday saturday sunday january february march april june july august september october november december latest best top result results image images on the
for in my and with from this that what how where when who cheap laptop mobile iphone android computer mac keyboard mouse charger shirt shoes watch glass wallpaper
""".split()
_LETTERS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
                    "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split(), strict=True))
_NUKTA = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "d", "ढ": "dh", "फ": "f"}
_SIGNS = dict(zip("ािीुूृेैोौॉॅ", "a i i u u ri e ai o au o e".split(), strict=True))
_VOWELS = dict(zip("अआइईउऊऋएऐओऔऑऍ", "a aa i ee u oo ri e ai o au o e".split(), strict=True))
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_WORD = re.compile(r"[\u0900-\u0963\u0970-\u097f]+")
_PLAIN = set("open close play pause search click press type save copy paste undo select".split())


def spell(word: str) -> str:
    """Letter by letter, without the vowels nobody says: करना is karna, not karana."""
    if not word:
        return ""
    out: list[list[str]] = []  # consonant (or none), its vowel, and "?" for one that is only implied
    i = 0
    while i < len(word):
        c = word[i]
        following = word[i + 1:i + 2]
        if c in _LETTERS:
            letter = _LETTERS[c]
            if following == "\u093c":
                letter, i = _NUKTA.get(c, letter), i + 1
                following = word[i + 1:i + 2]
            if following == "\u094d":
                out.append([letter, ""])
                i += 1
            elif following in _SIGNS and following:
                out.append([letter, _SIGNS[following]])
                i += 1
            else:
                out.append([letter, "?"])
        elif c in _VOWELS:
            out.append(["", _VOWELS[c]])
        elif c in "\u0902\u0901":
            out.append(["n", ""])
        i += 1
    for at in range(len(out) - 1, 0, -1):
        if out[at][1] != "?":
            continue
        last = at == len(out) - 1
        between = not last and out[at + 1][1] not in {"", "?"} and out[at - 1][1] != ""
        if last or between:
            out[at][1] = ""
    return "".join(a + ("a" if b == "?" else b) for a, b in out)


@lru_cache(maxsize=4096)
def _word(word: str, names: tuple[str, ...]) -> str:
    if known := LOANS.get(word) or HINDI.get(word) or WORDS.get(word):
        return known
    typed = spell(word)
    key = sound(word)
    if len(key) >= 2:
        near = [(fuzz.ratio(typed, w.lower()), w) for w in [*names, *ENGLISH] if sound(w) == key]
        if near and max(near)[0] >= (45 if len(key) > 2 else 60):
            return max(near)[1]
    return typed


def write(text: str, names: list[str] | tuple[str, ...] = ()) -> str:
    """The same words in English letters. Text that already is stays as it is."""
    if not _DEVANAGARI.search(text):
        return text
    names = tuple(n for n in names if " " not in n)
    out = _WORD.sub(lambda m: _word(m[0], names), text.translate(_DIGITS)).replace("।", ".").replace("॥", ".")
    return out[:1].upper() + out[1:] if out[:1].islower() and out.split()[0].lower() in _PLAIN else out


def _is_english(word: str, names: tuple[str, ...]) -> bool:
    return word.lower() in _VOCAB or word in names


_VOCAB = set(ENGLISH)


def odd(text: str) -> bool:
    """Not in English letters, so the audio is worth a second reading as English."""
    return bool(_DEVANAGARI.search(text) or _FOREIGN.search(text))


def _real(word: str) -> bool:
    return word.lower().strip("'") in _known_words() or len(word) == 1


@lru_cache(maxsize=1)
def _known_words() -> frozenset[str]:
    from prontus.correct import REAL, VERBS

    return frozenset({*REAL, *VERBS, *ENGLISH, "is", "it", "be", "am", "are", "was", "so", "do", "very", "should", "would", "could", "whatever", "instantly", "quickly", "also", "use"})


def pick(heard: str, english: str, names: list[str] | tuple[str, ...] = ()) -> str:
    """The better of two readings of the same audio: `heard` in either alphabet, and `english` with the model told to expect English."""
    if _FOREIGN.search(heard):
        # Chinese or Arabic letters are never what was said. Keep the English reading, or what is left without them.
        return english.strip() if english.strip() and not odd(english) else " ".join(_FOREIGN.sub(" ", heard).split())
    if not _DEVANAGARI.search(heard):
        return heard
    typed = write(heard, names)
    english = english.strip()
    if not english or _DEVANAGARI.search(english):
        return typed
    known = tuple(names)
    words = re.findall(r"[\w']+", typed)
    share = sum(_is_english(w, known) for w in words) / max(len(words), 1)
    hindi = [w for w in _WORD.findall(heard) if w not in LOANS and (w in HINDI or w in WORDS and WORDS.get(w, "") not in _VOCAB)]
    said, read = set(typed.lower().split()), set(re.findall(r"[\w']+", english.lower()))
    if any((w in said) != (w in read) for w in ("don't", "not", "no", "never", "off", "unmute", "mat", "nahi")):
        return typed  # "turn off" and "turn on" sound alike and mean the opposite
    alike = fuzz.ratio(sound(typed), sound(english))
    # A whole English sentence: no Hindi word in it, about as long, and it sounds the same.
    if not hindi and len(english.split()) >= len(words) * 0.6 and (alike >= 60 or share >= 0.5 and alike >= 40):
        return english
    # A longer sentence whose English reading is made of real words and sounds the same is English, even if a word or two of it
    # looks like Hindi: "in battery mode" is not "in बैटरी मोड में". Read as English, real Hindi turns into words that do not exist.
    read_words = re.findall(r"[A-Za-z']+", english)
    if len(read_words) >= 5 and alike >= 55 and sum(_real(w) for w in read_words) >= (0.7 if alike >= 75 else 0.85) * len(read_words):
        return english
    # A Hindi sentence with English words or names in it: take the spelling of those from the English reading.
    better = {sound(w): w.strip(".,!?") for w in english.split() if len(sound(w)) >= 2}

    def swap(m: re.Match) -> str:
        word = m[0]
        if word.lower() in _VOCAB or word in known or any(word == h for h in HINDI.values()) or word in WORDS.values():
            return word
        other = better.get(sound(word))
        return other if other and fuzz.ratio(other.lower(), word.lower()) >= 50 else word

    return re.sub(r"[A-Za-z']+", swap, typed)

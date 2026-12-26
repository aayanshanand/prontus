"""Reads web pages in the background, several at once, while the steps on screen go on.

Nothing is sent but the address: no cookies, no sign-in. It says who it is, so a site that wants no programs can refuse, and then
the page is opened in the browser instead. Addresses inside the home or office network are never fetched.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import urllib.request
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, urljoin, urlsplit

from prontus import weather

AT_ONCE, PATIENCE, MOST, WORDS = 6, 7.0, 1_500_000, 3500
WIKI = "https://en.wikipedia.org/w/api.php?action=query&generator=search&gsrlimit=2&prop=extracts&explaintext=1&exintro=1&exlimit=2&format=json&gsrsearch="
OWN = ("wiki:", "weather:")  # short names for two services that are there for programs
_SKIP = {"script", "style", "noscript", "svg", "template", "nav", "footer", "header", "form", "select", "iframe"}


class CannotRead(Exception):
    pass


def public(url: str) -> bool:
    """Whether this is a page on the internet, and not a router, a printer or something running on this Mac."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.port not in {None, 443}:
        return False
    try:
        found = {a[4][0] for a in socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)}
    except OSError:
        return False
    return bool(found) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found)


class _Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public(newurl):
            raise CannotRead("it leads somewhere I do not go")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Text(HTMLParser):
    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self.links, self._deep, self._href, self._said = base, [], [], 0, "", []

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._deep += 1
        elif tag == "a" and not self._deep:
            self._href, self._said = dict(attrs).get("href") or "", []

    def handle_endtag(self, tag):
        if tag in _SKIP and self._deep:
            self._deep -= 1
        elif tag == "a" and self._href:
            url, said = urljoin(self.base, self._href), " ".join(self._said)
            if hop := parse_qs(urlsplit(url).query).get("uddg"):  # a search result has the real address inside its own
                url = hop[0]
            if len(said) > 14 and url.startswith("https://") and url not in self.links and len(url) < 240:
                self.links.append(url)
                self.out.append(f"<{url}>")
            self._href = ""

    def handle_data(self, data):
        words = " ".join(data.split())
        if words and not self._deep:
            self.out.append(words)
            if self._href:
                self._said.append(words)


def text_of(html: str, base: str) -> tuple[str, list[str]]:
    """The words of a page, with the address after each link, and those addresses."""
    page = _Text(base)
    page.feed(html)
    body = re.sub(r"\s+", " ", " ".join(page.out))[:WORDS]
    return body, [u for u in page.links if u in body]


def fetch(url: str) -> tuple[str, list[str]]:
    if url.startswith("wiki:"):
        found = json.loads(_get(WIKI + quote_plus(url[5:].strip()))[0])
        pages = sorted((found.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 9))
        text = " ".join(f"{p['title']}: {p.get('extract', '')[:1600]}" for p in pages)
        if not text:
            raise CannotRead("Wikipedia has nothing on that")
        return " ".join(text.split()), []
    if url.startswith("weather:"):
        return weather.words(_get(weather.address(url[8:].strip()))[0]), []
    words, kind = _get(url)
    words, links = text_of(words, url) if "html" in kind else (words[:WORDS], [])
    if len(words) < 80:
        raise CannotRead("it needs a real browser")
    return words, links


def _get(url: str, patience: float = PATIENCE - 1) -> tuple[str, str]:
    if not public(url):
        raise CannotRead("that is not a page on the open internet")
    who = {"User-Agent": "Prontus/1.0 (personal assistant)", "Accept": "text/html,text/plain,application/json",
           "Accept-Language": "en-IN,en"}
    ask = urllib.request.Request(url, headers=who)  # noqa: S310
    try:
        with urllib.request.build_opener(_Careful()).open(ask, timeout=patience) as answer:
            kind = answer.headers.get_content_type()
            if kind not in {"text/html", "text/plain", "application/json", "application/xhtml+xml"}:
                raise CannotRead("it is not a page of text")
            return answer.read(MOST).decode(answer.headers.get_content_charset() or "utf-8", "replace"), kind
    except (OSError, ValueError) as e:
        raise CannotRead(str(e)[:80]) from e


class Reader:
    """Hands out pages to read and collects what came back."""

    def __init__(self, get: Callable[[str], tuple[str, list[str]]] = fetch):
        self._get, self._pool, self._going = get, None, {}
        self.links: set[str] = set()  # addresses found on pages. Nothing of the owner's can be in them, so they may be opened

    def start(self, url: str) -> None:
        self._pool = self._pool or ThreadPoolExecutor(AT_ONCE, thread_name_prefix="reading")
        if url not in self._going:
            self._going[url] = self._pool.submit(self._get, url)

    def forget(self) -> None:
        for going in self._going.values():
            going.cancel()
        self._going = {}
        self.links.clear()

    @property
    def busy(self) -> bool:
        return bool(self._going)

    def collect(self, check: Callable[[], None] = lambda: None) -> list[str]:
        """What each page said, in the order they were asked for. Waits a few seconds at most."""
        going, self._going, waited = self._going, {}, 0.0
        while waited < PATIENCE and wait(going.values(), timeout=0.1).not_done:
            check()
            waited += 0.1
        return [self._one(url, f) for url, f in going.items()]

    def _one(self, url: str, page: Future) -> str:
        if not page.done():
            page.cancel()
            return f"Could not read {url}: it took too long. Open it with url if it matters"
        if problem := page.exception():
            return f"Could not read {url}: {problem}. Open it with url if it matters"
        words, links = page.result()
        self.links.update(links)
        return f"Read {url}: {words}"

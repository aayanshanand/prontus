"""Builds the website into site/out: python site/build.py (needs the `markdown` package).

The guide page is made from docs/GUIDE.md, so the two cannot drift apart."""

import json
import re
import shutil
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "out"
URL = "https://tanmayarya29.github.io/prontus/"
REPO = "https://github.com/tanmayarya29/prontus"
GOOGLE = "zWSAZq-YgTXg763gTh8JMe7cXnHlB38gDe44uLkZQ6Q"  # proves to Search Console that the site is ours; it is public
INDEXNOW = "2c630780b73e5773240fdbe1e17efeb5"  # not a secret: it is served at this address so Bing and others accept our page list


def icon(path: str) -> str:
    return (f'<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{path}</svg>')


FEATURES = [
    ('<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>', "No model for everyday commands",
     "Opening apps, clicking by name, typing, sound and searches are handled by plain code on your Mac."),
    ('<path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z"/><path d="M6 11a6 6 0 0 0 12 0M12 17v4"/>',
     "English, Hindi and Hinglish", "Mix them freely: \u201cawaaz kam karo\u201d, \u201cyoutube pe lofi chalao\u201d."),
    ('<path d="M12 3 5 6v5c0 5 3 8 7 10 4-2 7-5 7-10V6z"/><path d="m9 12 2 2 4-4"/>', "Asks before risky steps",
     "It asks before paying, deleting, or sending what you did not tell it to send."),
    ('<rect x="4" y="5" width="16" height="11" rx="2"/><path d="M2 20h20"/>', "Offline if you want",
     "Use a model on your Mac, or none. Claude and free cloud models are optional."),
]


def page(name: str, title: str, about: str, body: str, data: dict | None = None) -> None:
    address = URL + ("" if name == "index.html" else name)
    proof = f'<meta name="google-site-verification" content="{GOOGLE}">' if name == "index.html" else ""
    ld = f'<script type="application/ld+json">{json.dumps(data)}</script>' if data else ""
    (OUT / name).write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><meta name="description" content="{about}"><link rel="canonical" href="{address}">
<meta property="og:type" content="website"><meta property="og:title" content="{title}"><meta property="og:description" content="{about}">
<meta property="og:url" content="{address}"><meta property="og:image" content="{URL}window.png">
<meta name="twitter:card" content="summary_large_image"><link rel="icon" href="icon.png"><link rel="stylesheet" href="style.css">{ld}
{proof}
</head><body><div class="wrap">
<nav aria-label="Main"><a class="home" href="./"><img src="icon.png" width="28" height="28" alt="">Prontus</a>
<a href="download.html">Download</a><a href="guide.html">Guide</a><a href="{REPO}/blob/main/CONTRIBUTING.md">Contribute</a><a href="{REPO}">GitHub</a></nav>
<main>{body}</main>
<footer>Prontus is open source under Apache-2.0. Version 0.1, early. Not affiliated with OpenAI or Anthropic.</footer>
</div></body></html>
""", encoding="utf-8")


def build() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    for f in (ROOT / "site" / "style.css", ROOT / "docs" / "icon.png", ROOT / "docs" / "window.png"):
        shutil.copy(f, OUT / f.name)

    cards = "".join(f'<div class="card">{icon(p)}<h3>{t}</h3><p>{d}</p></div>' for p, t, d in FEATURES)
    page("index.html", "Prontus: open source voice control for Mac, in English, Hindi and Hinglish",
         "A free, open source voice and text assistant that controls your Mac. Offline first. An open source alternative to Skydive.",
         f"""<h1>Say it, and your Mac does it.</h1>
<p class="lead">Prontus is an open source voice assistant for Mac. It works offline first, understands English, Hindi and Hinglish,
and handles most everyday commands without calling any model.</p>
<p><a class="button" href="download.html">Download</a><a class="button quiet" href="guide.html">Read the guide</a></p>
<img class="shot" src="window.png" width="1880" height="1320" alt="The Prontus main window with a request box and recent requests">
<h2>What makes it different</h2><div class="cards">{cards}</div>
<h2>An open source Skydive alternative</h2>
<p>ChatGPT Skydive sends your screen to the cloud. Prontus keeps plain commands on your Mac. Skydive is stronger on long visual work;
Prontus is free, can run offline and is built for Hindi and Hinglish. <a href="{REPO}#how-good-is-it">See the measured results and the comparison</a>.</p>""",
         {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Prontus", "applicationCategory": "UtilitiesApplication",
          "operatingSystem": "macOS", "softwareVersion": "0.1.0", "url": URL, "downloadUrl": URL + "download.html",
          "license": "https://www.apache.org/licenses/LICENSE-2.0", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}})

    page("download.html", "Download Prontus for Mac", "Install Prontus, the free open source voice assistant for Mac, with two commands.",
         f"""<h1>Download Prontus</h1>
<p class="lead">Free. There is no signed app yet, so you install it from the source with two commands in Terminal.</p>
<h2>You need</h2><ul><li>A Mac with Apple Silicon</li><li><a href="https://docs.astral.sh/uv/">uv</a></li>
<li><a href="https://ollama.com/download">Ollama</a>, only for a model on your Mac</li></ul>
<h2>Install</h2><pre><code>git clone {REPO}
cd prontus
./install.sh</code></pre>
<p>The installer asks before each large download. Keep the folder, because the app runs from it. Then allow Prontus under
System Settings, Privacy &amp; Security, Accessibility.</p>
<p><a class="button quiet" href="{REPO}/releases/latest">Release notes and source files</a><a class="button quiet" href="guide.html">What to do next</a></p>""")

    text = (ROOT / "docs" / "GUIDE.md").read_text(encoding="utf-8")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "toc"])
    body = re.sub(r"<table>.*?</table>", lambda m: f'<div class="table">{m[0]}</div>', body, flags=re.S)
    page("guide.html", "Prontus guide: install, voice commands, models and fixes",
         "How to install Prontus, what to say in English, Hindi or Hinglish, how to choose a model, and how to fix problems.", body)

    (OUT / f"{INDEXNOW}.txt").write_text(INDEXNOW)

    urls = "".join(f"<url><loc>{URL}{p}</loc></url>" for p in ("", "download.html", "guide.html"))
    (OUT / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>')


if __name__ == "__main__":
    build()

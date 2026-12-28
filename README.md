<p align="center"><img src="docs/icon.png" width="120" alt=""></p>
<h1 align="center">Prontus</h1>
<p align="center"><b>Say it, and your Mac does it.</b> Open source, offline first, in English, Hindi and Hinglish.</p>
<p align="center"><a href="https://tanmayarya29.github.io/prontus/">Website</a> · <a href="https://tanmayarya29.github.io/prontus/download.html">Download</a> · <a href="https://tanmayarya29.github.io/prontus/guide.html">Guide</a></p>
<p align="center">
  <a href="https://github.com/tanmayarya29/prontus/actions/workflows/ci.yml"><img src="https://github.com/tanmayarya29/prontus/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-Apache--2.0-0b7a77" alt="Apache 2.0"></a>
</p>

### Windows desktop preview

Use 64-bit Python 3.11–3.14 with the Python launcher. Clone into a private folder and run
`.\install.cmd` in PowerShell. This installs the Qt desktop app, adds **Prontus** to the Start menu
and downloads the offline English/Hindi recognition model (about 454 MB compressed). The first setup
uses local commands without an AI planner. Launch from Start or double-click `prontus.cmd`.

| Control | What it does |
| --- | --- |
| Ctrl + Alt + Space | Show or hide the floating bar |
| Ctrl + Alt + M | Listen for one spoken request or cancel it |
| Enter | Run the typed or transcribed request |
| Ctrl + Alt + . | Stop a request, microphone session or screen recording |
| Esc twice | Interrupt the running engine |
| Tray menu | Open Prontus, change bar size, speak, share a window, toggle replies or login, quit |

**Home** opens the same dashboard as macOS. **Knows you** manages personal details, facts, custom
phrases and learned plans. Use thumbs up or down to correct a result. **Models** includes the built-in
practice tests and their report. These features use local lessons and saved plans. They do not retrain model weights.

Open **Settings → Controls** for captures, voice ID, screen memory, and the Commands / OpenAI / Gemini
selector. **Settings → API keys** saves credentials in Windows Credential Manager. Explicit cloud questions
send the text you enter, even with the default offline command planner. Check model access, rate limits and
billing with your provider. When OpenAI returns 429, Prontus distinguishes billing problems from temporary rate
limits. **Ask Gemini instead** requires confirmation before sending the question to another provider.
Speak replies uses Windows speech or Gemini Live audio during a call.

- **Know your voice** asks for eight readings and downloads the speaker model on first use. It keeps a local voice
  profile. Matching can make mistakes. The voice profile is not an authentication mechanism.
- **Keep an eye on the screen** starts Windows OCR for the active window. Text stays in memory for up to
  ten minutes. Stop clears the buffer. OCR requires an installed Windows OCR language.
- **Share my screen and talk** prompts for a window or **Entire desktop** and requires confirmation.
  A selected window is shared only while in front. Entire desktop shares every connected display across
  app switches, including visible private content, notifications and annotations. Treat all visible content as
  shared. Capture pauses for detected sensitive foreground views and stops on lock. Gemini can answer about
  the last shared image.
  The optional hands-free checkbox lets the microphone resume after replies and sends recognized transcripts
  without review. Audio recognition runs locally. The Stop badge ends sharing. Live cannot issue desktop actions.

Use **Settings → Draw on screen** or say “draw on my screen” for freehand ink. Drag to draw, use
Ctrl+Z/Y for undo and redo, Ctrl+S to save transparent PNG ink only and Esc to dismiss. Planner annotations
are temporary overlays. Sketch steps preview validated vector shapes on the display.

Enable **Use classic Outlook this session** to include your default calendar and save new appointments
there. This requires a configured classic Outlook profile. It does not send meeting invitations. Timers and
reminders stay local. Wi-Fi, sleep, restart, shutdown and sign-out request confirmation.

Review is on by default. Clear the review checkbox to run a spoken request after a pause.
The microphone turns off before local decoding finishes. **Screenshot** saves all displays and **Select area**
opens Windows snipping. **Record** asks first, then records the desktop without audio until stopped or one hour
has elapsed. Other windows and notifications can appear in full-screen captures. Use **Captures** to find PNGs
and MP4s. Closing the window leaves Prontus in the tray. Use **Quit Prontus** to exit.

```powershell
.\prontus.cmd doctor
.\prontus.cmd mic
.\prontus.cmd do "open Notepad"
.\prontus.cmd do --after 3 "type hello"
.\prontus.cmd test --quick
.\.venv\Scripts\python -X utf8 tests\real_windows.py --voice --capture
.\.venv\Scripts\python -X utf8 tests\windows_services.py
```

Switch to a blank editable field during the delay. The Windows test script checks the Qt window, tray,
MP4 encoder with generated video, and command dispatch. The optional flags use local Windows text-to-speech
as recognition input and take an in-memory image of the test window. The final app launch is intercepted.
Run it on an unlocked interactive desktop with Prontus closed.

Windows uses UI Automation for selected apps, visible controls, text, shortcuts and pointer actions.
Some apps expose incomplete controls or prevent foreground activation. Timers, reminders and agenda entries
are local to Prontus. Leave the tray app running for notifications. Git Bash commands and script requests are
off by default. Enabled script requests appear for review. Settings, model files, local history and captures
live under `.venv\data` unless `PRONTUS_HOME` is set. Back up this folder before replacing the environment.

The service checks require the local speaker model. For an optional billable test of a generated image with
both providers, use the same service script with `--cloud`. No desktop or microphone data is used in this test.

Run `.\.venv\Scripts\python -X utf8 tests\windows_microphone.py` to check a physical microphone with local
speech recognition. This check never dispatches the spoken command.

Apple services and direct drawing into third-party editors remain platform differences. The rest of this guide covers macOS.

![The main window](docs/window.png)

> "open Notes and type buy milk" · "awaaz kam karo" · "youtube pe lofi chalao" · "reply that Friday works" · "is page pe refund ke baare mein kya likha hai"

Tools like OpenAI's Skydive send your screen to the cloud for every request. Prontus bets that **the fastest model call is the one you never
make**. Most everyday commands run in about a millisecond of thinking, with no model at all. The rest go to a small model on your Mac, and
only if you allow it, hard ones go to Claude or a free cloud model.

**Version 0.1, early.** It works on the author's Mac. Expect rough edges, and please [tell us what it got wrong](../../issues/new/choose).

## What it does
- **Acts:** opens apps, clicks by name, types, searches, scrolls, sound, music, Wi-Fi, timers, calendar, reminders, folders, terminal.
- **Understands:** three languages mixed freely, typos ("opun notes"), "don't" and "mat", and follow-ups ("no, the red one").
- **Learns:** "when I say good night, lock the screen" · "no, I meant Slack" · thumbs down. It reads each app's menus, so it knows their shortcuts.
- **Finishes long jobs:** it writes a plan, ticks it off on a card, reads several web pages at once, and stops to ask when it needs you.
- **Shows answers as cards:** tables, checklists, drafts, figures, live timers, your day. Copy them, save them in Notes, or add them to Reminders.
- **Listens:** offline speech, whispers too, with a second model that checks every phrase. It acts on what it hears; a switch in Settings makes it ignore other people talking.
- **Asks first** before it sends, deletes, buys, installs or runs a command. You can say yes by voice; for deleting and paying you have to name it: "yes, delete it".
- **Shows you:** the arrow of its logo flies to every step, and turns into a text cursor, a wheel or a tick as it works. Your mouse stays where it is. Esc twice stops it.
- **Sees what happens:** while a task runs it looks at the window several times a second, on your Mac. It notices when a page has finished loading, when
  a click did nothing, and messages that vanish again. In drawing apps it reads the words in the picture as well.
- **Begins while you talk:** at the first pause it opens and looks up what you have asked for so far. Anything that changes something waits until you are done.
- **Draws to explain:** arrows, ovals, underlines and a spotlight over the screen, as if by hand.
- **Share your screen and talk:** say "share my screen". It sees the front window once a second, hears you all the time, answers aloud, draws on the
  screen and does things when you ask. Uses Gemini Live with your own key, asks before the first time, and a sign with a Stop button stays on top.
- **Draws in your own app:** "draw a car" moves the pencil of the app in front along the outlines. An app without a pencil gets the picture pasted in.
  It looks whether the drawing really arrived before it says so.
- **Keeps an eye on the screen:** "what did that error say?" works after the message is gone, and "tell me when the download is finished" watches that
  window, also behind others. This Mac's own text recognition does it: ten minutes in memory, nothing saved, password apps and private windows left out.
- **Designs:** in Figma, Illustrator, Penpot, Affinity and Inkscape a whole screen or poster goes in as editable layers. It looks at the result before it says done.
- **Learns how you say things:** what it mishears twice in the same way it puts right from then on. For a phrase that stays unclear it can ask Gemini, if you allow that.
- **Knows your voice:** say "learn my voice" and read eight sentences. From then on it ignores other people, songs and videos, and only you can say yes
  to a question. The voice stays on your Mac as numbers, never as sound. While the screen is locked the microphone is off.
- **Lends its hands** to Claude Code, Claude desktop, Codex, Gemini CLI, Copilot and Cursor over MCP.

## How good is it?
`prontus test` runs 174 everyday requests through the whole app, on made-up screens. On a 16 GB Apple Silicon Mac, 24 December 2026, with
`qwen3.5:4b` and Claude Haiku helping, it got **167 right**: all 128 that need no model, and 39 of 46 that do, at 1.7 s for a typical one. We
wrote the test and fixed what earlier runs got wrong, so expect less on requests nobody thought of. Run it yourself, and send us the misses.
With Claude Haiku alone (`--model claude-code`, 25 December) it was 167 and 169 in two runs, at 2.1 s.

`prontus test --long` runs 25 longer jobs on screens that change: forms that complain, lists with more pages, carts, two apps at once. A job
counts only if the right thing is there at the end. With Claude Haiku alone it finished 22 of 25 and then 20 of 25
(25 December, 2 to 87 s each). The five hardest were added that day; before, it was 17 of 20.

`prontus test --voice` lets the Mac's own Indian voices speak 20 requests. On battery in Low Power Mode: 15 heard exactly right, 11 words in a hundred
wrong, and 0.9 s from the last sound to the finished request. While you pause it already reads the window, and lets the model begin once the
words are known. Nothing is done before you have finished. Switch that off with `think_ahead = false`.

| | Skydive | Prontus |
|---|---|---|
| Plain commands | cloud model | no model |
| Long visual jobs, live video, design apps | **strong** | weak: it reads controls, watches the window while it works, reads the words in drawings, and can drag |
| Which model | GPT-6.1 Terra | yours: local, Claude, Gemini, Groq, OpenRouter. If one stalls, the next one answers |
| Hindi and Hinglish | not tested by us | built for it |
| Talking with your screen shared | yes | yes, with Gemini Live and your own free key |
| Runs offline | no | yes |
| Price | from $100 a month, about 5 hours a week (19 December 2026) | free, plus whatever model you choose |
| Systems | macOS, Windows | macOS |

Sources and dates: [docs/RESEARCH.md](docs/RESEARCH.md). Not affiliated with OpenAI or Anthropic.

## Install
You need an Apple Silicon Mac, [uv](https://docs.astral.sh/uv/) and, for the local model, [Ollama](https://ollama.com/download).

```sh
git clone https://github.com/tanmayarya29/prontus && cd prontus
./install.sh
```

It asks before each download, and before anything may leave your Mac. Then switch on Prontus where macOS asks for it, and try
"open Notes and type hello".

**[The user guide](docs/GUIDE.md)** covers first run, what to say, choosing a model, fixing problems and uninstalling.

| Keys | Does |
|---|---|
| Control-Option-Space | show the bar |
| Control-Option-M | microphone |
| Esc twice | stop |

## Private by design
Requests, history, memory and what it learned stay in `~/.prontus`, readable only by you. With `offline = true` no model or helper outside your Mac sees anything. What you ask for from the internet, such as a web search, the weather or a speed test, still goes online.
Screen sharing, once you agree to it, stays on whenever Prontus runs until you say "stop sharing" (`live_always = false` changes that). While you share your screen, your voice and pictures of the front window go to Google, and on its free plan Google may use them. If you allow a helper such as Claude, the text of the front window goes to it for hard requests and very busy windows. Passwords are never
typed, and password managers are never read. More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [SECURITY.md](SECURITY.md).

## Make it yours
A skill is a few lines of TOML:

```toml
name = "Linear"
app = "Linear"
[[command]]
say = ["new issue {title}"]
steps = [["open", "Linear"], ["press", "c"], ["type", "{title}"]]
```

`prontus skills --add linear.toml`. Other commands: `prontus models`, `prontus helper claude`, `prontus connect`, `prontus phone` (use your Mac from
your phone), `prontus terminal on`, `prontus doctor`.

## Help
The best contribution is one request it got wrong. [CONTRIBUTING.md](CONTRIBUTING.md) has the rest, and [docs/ROADMAP.md](docs/ROADMAP.md) says what
is next. Apache-2.0.

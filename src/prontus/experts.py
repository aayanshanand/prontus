# ruff: noqa: E501 (one line of know-how per task)
"""What somebody who knows an app well would do in it: the quick way, the usual mistake, and when to stop and ask.

Websites count as apps of their own, told apart by the title of the window. Each line starts with the words it is about, and only
the lines that fit the request are given to the model, because every extra word makes it slower.
"""

from __future__ import annotations

import re

from prontus.hindi import WORDS as _HI

# Title of the window -> site. The browser's own guide still applies as well.
SITES = [(re.compile(p, re.I), name) for p, name in [
    (r"\byoutube\b(?! music)", "YouTube"), (r"\bgmail\b", "Gmail"), (r"google calendar", "Google Calendar"), (r"google docs", "Google Docs"),
    (r"google sheets", "Google Sheets"), (r"google slides", "Google Slides"), (r"google drive|my drive", "Google Drive"), (r"google maps", "Google Maps"),
    (r"google search", "Google Search"), (r"linkedin", "LinkedIn"), (r"whatsapp", "WhatsApp"), (r"\bgithub\b|pull request #|issue #", "GitHub"), (r"amazon", "Amazon"),
    (r"flipkart", "Flipkart"), (r"spotify", "Spotify"), (r"\bnotion\b", "Notion"), (r"figma", "Figma"), (r"excalidraw", "Excalidraw"), (r"draw\.io|diagrams\.net|\.drawio", "draw.io"), (r"\bcanva\b", "Canva"), (r"photopea", "Adobe Photoshop"), (r"penpot", "Figma"), (r"chatgpt", "ChatGPT"), (r"\bclaude\b", "Claude"),
    (r"\bjira\b|atlassian", "Jira"), (r"instagram", "Instagram"), (r"/ x\b|twitter", "X"), (r"netflix", "Netflix"), (r"overleaf", "Overleaf"), (r"leetcode", "LeetCode"),
    (r"irctc", "IRCTC"), (r"swiggy|zomato", "Food delivery"),
]]

# Whichever app: how careful, capable people work.
ALWAYS = "Check the right account, person or file is open before writing. Never send, pay, publish or delete without a yes. Finish with what changed, in one sentence."

KNOW = {
    "YouTube": """
*|Results are links that end in their length, such as 4 minutes, 22 seconds. Skip Sponsored and Shorts. It is playing when there is a Pause button.
play watch music song video gaana chalao|Click the first real result. For long background music prefer one that lasts over an hour or a Mix.
pause resume stop|k pauses and plays. space may scroll the page instead.
skip forward back rewind seconds aage peeche|l goes 10 seconds ahead, j 10 back, shift+n plays the next video.
fullscreen full screen bada|f is full screen, t is theatre mode, i the small player.
speed fast slow tez|shift+. is faster, shift+, slower.
caption subtitle|c turns captions on and off.
ad skip|Click Skip when it shows. It appears after about five seconds.
transcript summary summarize|Open "...more" under the title, then Show transcript, and read it from the screen.
""",
    "Gmail": """
*|Rows show sender, subject, a preview and the date. An unread row says unread.
reply jawab|Open the mail, then r replies, a replies to all. Write the answer and leave Send to the owner.
compose write new mail email likho|c starts a new mail: To, press tab, Subject, press tab, then the text. cmd+return sends (risky).
search find dhundo|/ goes to search. from:name, subject:word, has:attachment, is:unread, newer_than:7d, larger:10M narrow it down.
unread important top latest summary summarize|Search is:unread newer_than:2d first, then read sender and subject from the rows. Never read out codes or passwords.
archive delete clean unsubscribe|e archives, which can be undone. # deletes (risky). For newsletters search unsubscribe. Work in small batches and say how many.
label folder move|l adds a label, v moves.
attachment download|Attachments are at the bottom of the mail.
""",
    "Google Calendar": """
create add meeting event schedule lagao|c makes an event. Quick way: the address calendar.google.com/calendar/render?action=TEMPLATE&text=TITLE. Inviting people sends mail (risky).
today week month day|t is today, d day, w week, m month.
free time slot khali|Look at the week view, and count meetings that overlap once.
""",
    "Google Docs": """
*|The text of the page may not be in the list of controls. The menus are.
find replace|cmd+shift+h finds and replaces. cmd+/ searches every command by name.
heading title style|cmd+option+1 to 6 set headings. Use real headings, not bold text, so the outline works.
comment suggest|cmd+option+m comments. Switch to Suggesting before editing somebody else's document.
download export pdf word|File > Download.
share|Share changes who can see it (risky). Ask who, and whether they may edit.
""",
    "Google Sheets": """
*|Jump to a cell with the name box at the top left: type A1, press return. Then type the value and press return.
sum total add average formula|Start with =, for example =SUM(B2:B20). Use whole ranges and never type a total by hand.
filter sort|Select the header row, then Data > Create a filter. Sort the whole table, not one column, or rows get mixed up.
chart graph|Select the data with its header, then Insert > Chart.
duplicate clean|Data > Data cleanup removes duplicates and spaces.
freeze header|View > Freeze > 1 row.
lookup match|=XLOOKUP(key, keys, values, "none") is safer than VLOOKUP.
""",
    "Google Slides": "new slide|ctrl+m adds a slide. cmd+d duplicates. cmd+return presents.\ntext design|One idea a slide, and at most six short lines.",
    "Google Drive": "search find|/ searches. type:pdf, owner:me and before:2026-01-01 narrow it down.\nshare|Sharing changes who can see it (risky).\nupload new|shift+t new document, shift+s new sheet.",
    "Google Maps": "directions route distance kitna door|Directions, then the two places. Say time and distance for the mode asked, and mention traffic if it is shown.\nnear restaurant cafe|Search for the thing itself, then read name, rating and closing time.",
    "Google Search": """
*|Answer from the box at the top or the first good results, and name the source. Skip Sponsored ones.
weather mausam|Read temperature, sky and chance of rain, for the place shown.
price cheapest compare sasta|Compare at least three results, with the same model and size, and say which site.
flight hotel train|Prices depend on dates. Ask for the dates if they were not given.
""",
    "LinkedIn": """
job apply|Jobs, then the filters Easy Apply, Date posted and Experience level. Fill in the form, stop before Submit (risky).
message connect invite|A short note that names a reason works best: under 300 characters. Sending is for the owner (risky).
post|Start a post. First line decides who reads on. Publishing is for the owner (risky).
profile headline about|Headline: role, what you build, main skills. About: results with numbers first.
""",
    "WhatsApp": """
message send bhejo likho|Search the name, open the chat, check the name at the top, then type. return sends (risky).
group|Say clearly when it is a group, because everybody in it reads the message.
unread new|Unread chats have a number. Read the names and first lines, do not open all of them: opening shows them as read.
""",
    "GitHub": """
search file find code|t finds a file, / searches. In a repository . opens it in an editor.
pull request pr review|Files changed, then comment on lines. Approve and Merge are for the owner (risky).
issue bug|Title says what goes wrong. Text: what you did, what happened, what you expected, version.
clone|Code > copy the HTTPS address.
""",
    "Amazon": "buy order cart|Check seller, size, total with delivery and the return time. Add to Cart is fine, Buy Now and Place order are not without a yes (risky).\nfind cheap best search|Filter by customer rating 4 and up and by price, skip Sponsored, compare price per unit and the number of ratings.",
    "Spotify": "play music song gaana chalao|Search, then double click the song or press the green Play button. It plays when the button says Pause.\nplaylist add|Right click the song > Add to playlist.",
    "Notion": "table database|/table makes one. Each row is a page.\nnew page note|cmd+n. Start with a title, then / for blocks.\nsearch find|cmd+p.",
    "Excalidraw": "*|v selects, r rectangle, d diamond, o ellipse, a arrow, l line, p pencil, t text. Drag to draw, cmd+a and shift+1 to see all. Hold a tool with q.\ndiagram flowchart architecture|More tools > Mermaid to Excalidraw turns text into a whole diagram, far quicker than single boxes.",
    "draw.io": "diagram flowchart architecture uml|Arrange > Insert > Mermaid makes a whole diagram from text in one go. Then only correct it.\nalign tidy layout|Select all, Arrange > Layout.\n*|Double-click an empty part to add a shape. Drag from the blue arrows at its edge to connect. cmd+a selects all, cmd+shift+h fits it into the window.",
    "Canva": "*|t adds text, r a rectangle, c a circle, l a line, / opens the search for everything. Start from a template and change its words.\nalign position|Select, then Position.\nexport download|Share > Download.",
    "Adobe Photoshop": "*|Look which layer is selected first. v move, b brush, e eraser, t type, m marquee, w quick selection, i eyedropper, [ and ] brush size, cmd+t transform, cmd+j copies the layer, cmd+d drops the selection.\nbackground remove cut out|Quick action Remove Background, or Select > Subject and then a layer mask. Never erase the original.\ncolour color bright contrast|Use an adjustment layer, so it can be undone.",
    "Blender": "*|The pointer has to be over the 3D view. g moves, r turns, s scales, then x, y or z, a number and return. shift+a adds, tab switches to editing, x deletes, numpad . frames it.",
    "Keynote": "slide presentation design|cmd+shift+n adds a slide. One idea a slide, six lines at most. Arrange in the sidebar has exact positions and sizes.",
    "Figma": "*|A whole screen or poster goes in with one sketch step, as layers. Then rename and correct single layers. v select, f frame, r rectangle, o ellipse, l line, p pen, shift+p pencil, shift+1 shows everything, cmd+/ finds any command. X, Y, W, H and colour take exact values in the right sidebar.\ncomponent reuse|cmd+option+k makes a component. Change the main one, not the copies.\nspacing layout align|shift+a adds auto layout. Use steps of 4 or 8.\nexport|Select, then Export at the bottom right.\ntext|t, then click. Two or three sizes are enough for one screen.",
    "ChatGPT": "ask prompt question|Type in the message field and press return. Give the aim, the context and the form the answer should have.",
    "Claude": "ask prompt question|Type in the message field and press return. Give the aim, the context and the form the answer should have.",
    "Jira": "create ticket issue bug|c creates. Summary, then steps, expected and actual result, and priority.\nboard move status|Drag the card or change Status in it.",
    "X": "post tweet|n starts a post, up to 280 characters. Posting is for the owner (risky).",
    "Netflix": "play watch|Search the title, open it, press Play.",
    "LeetCode": "solve problem code|Say the idea and its running time first. Then write the code, press Run, and leave Submit to the owner.",
    "IRCTC": "train ticket book|Station codes, date and class first. Passengers and payment are for the owner (risky).",
    "Food delivery": "order food|Check address, restaurant and total. Placing the order is for the owner (risky).",
    "Finder": """
clean junk duplicate space delete saaf|Sort by size first. Move to Trash, which can be undone, and never empty it without a yes (risky).
find search file dhundo|cmd+f, then narrow by kind and date. mdfind in the terminal is quickest.
organise organize sort folder|Folders by project or month, not by file type. Say the plan before moving many files.
rename many|Select them, right click > Rename.
""",
    "Notes": "list todo checklist|cmd+shift+l makes it a checklist.\nwrite note likho|First line is the title. Short lines and headings.",
    "Mail": "reply jawab|cmd+r, write, leave sending to the owner.\nsearch find|cmd+option+f, then a name or a word.",
    "Calendar": "event meeting schedule|cmd+n, type it as a sentence with day and time. Check for something at the same time first.",
    "Slack": """
message send reply|cmd+k, name, return. Answer in a thread when there is one. return sends (risky).
channel post announce|One message, most important thing first. @channel wakes everybody (risky).
unread catch summary|cmd+shift+a shows all unread. Group it by channel: needs an answer, good to know.
""",
    "Visual Studio Code": """
write code program script file binary function banao likho|Make it with a file step: a new file with the whole text, never typed over the one that is open.
format unformatted indent|shift+option+f only works with a formatter for that language installed. If nothing changes, say so and name one: clang-format in the C/C++ extension, Prettier, Black.
undo wrong messed broke restore|cmd+z in small steps, looking in between. Never clear the file. File > Revert File goes back to what was saved, and Timeline in the sidebar has older versions.
error bug fix debug|Read the first error, not the last. cmd+shift+m lists problems, f8 goes to the next one. f5 debugs.
rename refactor|f2 renames everywhere. Search and replace also changes strings and comments.
run test terminal|ctrl+` opens the terminal. Use the project's own command from its README or package.json.
git commit push|ctrl+shift+g. Look at the changes first, one topic a commit. Pushing is for the owner (risky).
find search|cmd+p file, cmd+t symbol, cmd+shift+f everywhere.
""",
    "Terminal": """
*|Look before changing: pwd, ls and git status first. Explain a command that deletes or overwrites (risky).
git commit push|git status, git diff, git add -p, git commit. Never force push to a shared branch.
port busy kill process|lsof -i :3000 shows who uses it.
disk space large|du -sh * | sort -h shows the largest last.
install|brew for tools, uv or npm inside the project for libraries.
""",
    "Docker Desktop": "space clean disk|docker system df shows what is used. docker system prune deletes stopped containers (risky), with -a also images.\nlogs error crash|docker compose logs -f name. Exit code 137 means it ran out of memory.\nstart run|docker compose up -d in the folder of the project.",
    "Microsoft Excel": """
*|ctrl+g goes to a cell: type it, press return, then type the value.
sum total formula average|=SUM(B2:B20). Use ranges and never type a total by hand.
table filter sort|cmd+t makes a real table: filters, stripes, and formulas that fill themselves.
chart graph|Select the data with its header, then Insert > Recommended Charts.
lookup match|=XLOOKUP(key, keys, values, "none").
pivot summary group|Insert > PivotTable: rows are what you group by, values what you add up.
""",
    "Microsoft Word": "heading title format style|Use the Heading styles, so a contents page can be made.\nreview change track comment|Review > Track Changes before editing somebody else's text.\npdf export|File > Save As > PDF.",
    "Microsoft PowerPoint": "slide design text|One idea a slide, a title that says the point, at most six short lines, 24 points or more.\npresent|cmd+return starts here.",
    "System Settings": "find setting change|cmd+f and the name of the setting is quicker than looking through the list. Say what it was before changing it.",
    "Photos": "find search|cmd+f understands things, places, dates and people.\nedit|return edits. Everything can be undone with Revert to Original.",
}
KNOW["Cursor"] = KNOW["Visual Studio Code"]
KNOW["iTerm"] = KNOW["Terminal"]
KNOW["Flipkart"] = KNOW["Amazon"]
KNOW["Microsoft Outlook"] = KNOW["Mail"]
KNOW["Google Chrome"] = "tab many close|cmd+shift+a searches open tabs.\nform fill|Fill from top to bottom and stop before Submit.\nslow|Window > Task Manager shows the tab that is slow."
KNOW["Safari"] = KNOW["Google Chrome"].replace("cmd+shift+a searches open tabs", "cmd+shift+\\ shows all tabs")
_LINES = {app: [(set(words.split()), fact) for words, _, fact in (line.partition("|") for line in text.strip().splitlines())] for app, text in KNOW.items()}
BROWSERS = {"google chrome", "safari", "arc", "brave browser", "firefox", "microsoft edge", "dia", "comet", "vivaldi", "opera", "zen", "chatgpt atlas"}


def place(app: str, title: str) -> str:
    """The app, or the website in the browser's front tab."""
    if app.lower() in BROWSERS:
        # The browser adds its own name and the profile at the end.
        return next((name for pattern, name in SITES if pattern.search(title)), app)
    return app


def advice(app: str, title: str, request: str, most: int = 4) -> str:
    """The lines an expert would think of for this request, best first. Empty for an app nobody wrote about."""
    where = place(app, title)
    lines = _LINES.get(where)
    if not lines:
        return ""
    words = {_HI.get(w, w).lower() for w in re.findall(r"[\w\u0900-\u097f]+", request)} | set(re.findall(r"[a-z]+", request.lower()))
    words |= {w[:-1] for w in words if w.endswith("s") and len(w) > 3}
    scored = [(2 * len(keys & words) + ("*" in keys), n, fact) for n, (keys, fact) in enumerate(lines)]
    best = [fact for score, _, fact in sorted(scored, key=lambda s: (-s[0], s[1])) if score > 0][:most]
    return f"In {where}, someone who knows it well: {' '.join(best)}" if best else ""

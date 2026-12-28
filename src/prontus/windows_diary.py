"""Local Windows calendar and reminders. Notifications come from the tray app."""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta


@contextmanager
def outlook():
    """Use classic Outlook on the calling thread. Never create a meeting or send invitations."""
    import pythoncom
    import win32com.client

    from prontus.backends.base import ActionFailed

    pythoncom.CoInitialize()
    try:
        yield win32com.client.Dispatch("Outlook.Application")
    except pythoncom.com_error as exc:
        raise ActionFailed("Check your classic Outlook profile or switch off Outlook in Settings.") from exc
    finally:
        pythoncom.CoUninitialize()


def appointments(app, start, end):
    # Outlook's recurrence expansion must be sorted by Start and bounded before iteration.
    items = app.GetNamespace("MAPI").GetDefaultFolder(9).Items
    items.Sort("[Start]")
    items.IncludeRecurrences = True
    query = f"[Start] < '{end:%m/%d/%Y %I:%M %p}' AND [End] > '{start:%m/%d/%Y %I:%M %p}'"
    rows = []
    for item in items.Restrict(query):
        first, last = item.Start.replace(tzinfo=None), item.End.replace(tzinfo=None)
        if first < end and last > start:
            rows.append((first, last, str(item.Subject or "Busy"), bool(item.AllDayEvent)))
        if len(rows) >= 500:
            break
    return rows


class Diary:
    def __init__(self, home):
        self.outlook = False
        self.path = home / "agenda.sqlite3"

    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE IF NOT EXISTS agenda (title TEXT, start REAL, minutes INTEGER, sent INTEGER DEFAULT 0)")
        return db

    def add_event(self, title, moment, minutes):
        if minutes and self.outlook:
            with outlook() as app:
                appointment = app.CreateItem(1)
                appointment.Subject = title
                appointment.Start = moment.astimezone()
                appointment.Duration = minutes
                appointment.Save()
            return True
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO agenda(title,start,minutes) VALUES(?,?,?)",
                       (title, moment.timestamp() if moment else None, minutes))
        return True

    def remind(self, title, moment):
        return self.add_event(title, moment, 0)

    def events(self, days):
        start = datetime.combine(datetime.now().date() + timedelta(days=days), datetime.min.time())
        end = start + timedelta(days=1)
        with closing(self.connect()) as db:
            rows = db.execute("SELECT title,start,minutes FROM agenda WHERE minutes>0 AND start<? "
                              "AND start+minutes*60>? ORDER BY start", (end.timestamp(), start.timestamp()))
            result = [(datetime.fromtimestamp(at), datetime.fromtimestamp(at + n*60), title, False)
                      for title, at, n in rows]
        if self.outlook:
            with outlook() as app:
                result.extend(appointments(app, start, end))
        return sorted(result, key=lambda row: row[0])

    def due(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = datetime.now().timestamp()
            items = db.execute("SELECT title FROM agenda WHERE sent=0 AND start<=? ORDER BY start", (now,)).fetchall()
            if items:
                db.execute("UPDATE agenda SET sent=1 WHERE sent=0 AND start<=?", (now,))
            return [row[0] for row in items]

    def pending(self):
        with closing(self.connect()) as db:
            return [title for title, in db.execute("SELECT title FROM agenda WHERE sent=0 AND minutes=0 ORDER BY start")]

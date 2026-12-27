"""Local Windows calendar and reminders. Notifications come from the tray app."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta


class Diary:
    def __init__(self, home):
        self.path = home / "agenda.sqlite3"

    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE IF NOT EXISTS agenda (title TEXT, start REAL, minutes INTEGER, sent INTEGER DEFAULT 0)")
        return db

    def add_event(self, title, moment, minutes):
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
            return [(datetime.fromtimestamp(at), datetime.fromtimestamp(at + n*60), title, False)
                    for title, at, n in rows]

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

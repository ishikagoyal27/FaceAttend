"""SQLite storage, input validation and CSV export."""
import csv
import re
import sqlite3
from datetime import datetime
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
FACES = DATA / "faces"
COLUMNS = ["Person ID", "Name", "Date", "Time"]


def validate(pid, name):
    pid, name = pid.strip().upper(), " ".join(name.split())
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,19}", pid):
        raise ValueError("ID: 1-20 letters, digits, - or _ (start with a letter or digit).")
    if not (2 <= len(name) <= 50 and name[0].isalpha()
            and all(c.isalpha() or c in " .'-" for c in name)):
        raise ValueError("Name: 2-50 characters; letters, spaces, . ' - only.")
    return pid, name


class Database:
    def __init__(self, path=DATA / "attendance.db"):
        FACES.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(path)
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS people(
                label INTEGER PRIMARY KEY AUTOINCREMENT,
                pid TEXT UNIQUE NOT NULL, name TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS attendance(
                pid TEXT NOT NULL, name TEXT NOT NULL,
                day TEXT NOT NULL, time TEXT NOT NULL,
                UNIQUE(pid, day));  -- one entry per person per day
        """)

    def people(self):
        """Return {numeric label: (id, name)}."""
        rows = self.con.execute("SELECT label, pid, name FROM people")
        return {label: (pid, name) for label, pid, name in rows}

    def exists(self, pid):
        return any(p == pid for p, _ in self.people().values())

    def add_person(self, pid, name):
        with self.con:
            self.con.execute("INSERT INTO people(pid, name) VALUES (?, ?)", (pid, name))

    def delete_person(self, pid):
        """Remove the registration. Attendance history is kept."""
        with self.con:
            self.con.execute("DELETE FROM people WHERE pid = ?", (pid,))

    def mark(self, pid, name):
        """Return True if newly marked, False if already marked today."""
        now = datetime.now()
        with self.con:
            cur = self.con.execute(
                "INSERT OR IGNORE INTO attendance VALUES (?, ?, ?, ?)",
                (pid, name, now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S")))
        return cur.rowcount == 1

    def records(self, search=""):
        like = f"%{search.strip()}%"
        return self.con.execute(
            "SELECT pid, name, day, time FROM attendance "
            "WHERE pid LIKE ? OR name LIKE ? OR day LIKE ? "
            "ORDER BY day DESC, time DESC", (like, like, like)).fetchall()

    def export_csv(self, path, rows):
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(COLUMNS)
            writer.writerows(rows)

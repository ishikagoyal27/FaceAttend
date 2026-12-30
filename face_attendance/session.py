"""Admin password and class-session tables. Adds tables only; old data is untouched."""
import hashlib
import hmac
import os
from datetime import datetime


class Sessions:
    def __init__(self, db):
        self.db, self.con = db, db.con
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS admin(salt BLOB, hash BLOB);
            CREATE TABLE IF NOT EXISTS sessions(
                id INTEGER PRIMARY KEY, class TEXT, subject TEXT, teacher TEXT,
                day TEXT, started TEXT, ended TEXT, present INTEGER, total INTEGER);
            CREATE TABLE IF NOT EXISTS session_attendance(
                session_id INTEGER, pid TEXT, name TEXT, day TEXT, time TEXT,
                status TEXT, UNIQUE(session_id, pid));
            CREATE TABLE IF NOT EXISTS session_events(
                session_id INTEGER, time TEXT, pid TEXT, name TEXT, event TEXT, status TEXT);
        """)

    def _hash(self, password, salt):
        return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)

    def has_admin(self):
        return self.con.execute("SELECT 1 FROM admin").fetchone() is not None

    def set_password(self, password):
        salt = os.urandom(16)
        with self.con:
            self.con.execute("INSERT INTO admin VALUES (?, ?)", (salt, self._hash(password, salt)))

    def check(self, password):
        row = self.con.execute("SELECT salt, hash FROM admin").fetchone()
        return bool(row) and hmac.compare_digest(self._hash(password, row[0]), row[1])

    def open_session(self):
        return self.con.execute("SELECT id, class, subject, teacher, day FROM sessions "
                                "WHERE ended IS NULL").fetchone()

    def start(self, klass, subject, teacher, day):
        with self.con:
            self.con.execute("INSERT INTO sessions(class, subject, teacher, day, started) "
                             "VALUES (?,?,?,?,?)", (klass, subject, teacher, day,
                                                    datetime.now().isoformat(" ", "seconds")))

    def present(self, sid):
        return {r[0] for r in self.con.execute(
            "SELECT pid FROM session_attendance WHERE session_id=?", (sid,))}

    def mark(self, sid, pid, name):
        """True if newly marked. Also keeps the original daily history up to date."""
        now = datetime.now()
        with self.con:
            new = self.con.execute(
                "INSERT OR IGNORE INTO session_attendance VALUES (?,?,?,?,?,?)",
                (sid, pid, name, f"{now:%Y-%m-%d}", f"{now:%H:%M:%S}", "Liveness verified")
            ).rowcount == 1
        self.db.mark(pid, name)
        return new

    def end(self, sid):
        """Close the session and return (present, absent, percentage)."""
        registered = {p for p, _ in self.db.people().values()}
        here = self.present(sid)
        present, total = len(here), len(registered | here)
        with self.con:
            self.con.execute("UPDATE sessions SET ended=?, present=?, total=? WHERE id=?",
                             (datetime.now().isoformat(" ", "seconds"), present, total, sid))
        return present, total - present, round(100 * present / total) if total else 0

    def rows(self, sid):
        return self.con.execute(
            "SELECT a.pid, a.name, a.day, a.time, s.class, s.subject, s.id, a.status "
            "FROM session_attendance a JOIN sessions s ON s.id = a.session_id "
            "WHERE s.id=?", (sid,)).fetchall()

    def add_event(self, sid, pid, name, event, status):
        with self.con:
            self.con.execute("INSERT INTO session_events VALUES (?,?,?,?,?,?)",
                             (sid, f"{datetime.now():%H:%M:%S}", pid or "-", name, event, status))

    def events(self, sid):
        return self.con.execute("SELECT time, pid, name, event, status FROM session_events "
                                "WHERE session_id=? ORDER BY rowid DESC", (sid,)).fetchall()

    def used(self, column):
        """Earlier class or subject names, for the drop-down lists."""
        assert column in ("class", "subject")
        return [r[0] for r in self.con.execute(f"SELECT DISTINCT {column} FROM sessions")]

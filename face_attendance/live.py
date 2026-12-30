"""Live classroom attendance: session controls, background camera and liveness."""
import csv
import queue
import sys
import threading
import time
import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, messagebox, simpledialog

import customtkinter as ctk
import cv2
from PIL import Image, ImageTk

from liveness import TEXT, Challenge, Landmarks
from session import Sessions
from ui import BLUE, MUTED, PURPLE, WHITE, Dashboard, button, card, label

GREEN, YELLOW, RED = "#15975a", "#c77f06", "#d64560"
COLORS = {"Attendance marked": GREEN, "Already marked": YELLOW, "Unknown face": RED,
          "Liveness failed": "#a3153a", "Recognition successful": BLUE}
STOPPED = "Camera is currently stopped. Start the camera to begin face detection."
IDLE = dict(pid=None, crop=None, score=None, recognition="Waiting for face detection.",
            liveness="Waiting for face", challenge="")


class Worker(threading.Thread):
    """Reads and analyses frames. It never touches Tk or the database.
    With active=False it only previews recognition."""

    def __init__(self, engine, landmarks, people, done, active=True):
        super().__init__(daemon=True)
        self.engine, self.landmarks, self.people = engine, landmarks, people
        self.done, self.active = set(done), active
        self.events, self.quit, self.frame = queue.Queue(), threading.Event(), None
        self.challenge = self.target = None
        self.passed, self.streak, self.last, self.cool = False, (None, 0), {}, 0
        self.state, self.note, self.seen, self.born = IDLE, "", 0, 0

    def emit(self, event, pid=None, name="Unknown", status="", every=8):
        key, now = (event, pid), time.time()
        if self.active and now - self.last.get(key, 0) >= every:
            self.last[key] = now
            self.events.put((event, pid, name, status))

    def fail(self, reason):
        if self.challenge:
            self.emit("Liveness failed", *self.target, reason, every=0)
            self.cool, self.note = time.time() + 3, "Verification failed"
        self.challenge, self.passed, self.streak = None, False, (None, 0)

    def run(self):
        camera, failures = None, 0
        try:
            camera = cv2.VideoCapture(0, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
            if not camera.isOpened():
                raise RuntimeError("Could not open the webcam. Check permission and other apps.")
            while not self.quit.is_set():
                ok, frame = camera.read()
                if not ok:
                    failures += 1
                    if failures > 30:
                        raise RuntimeError("Camera disconnected.")
                    time.sleep(0.05)
                    continue
                failures = 0
                try:
                    self.process(frame)
                except Exception as error:
                    self.fail("Recognition error")
                    self.state = dict(IDLE, recognition=f"Recognition failed: {error}")
                self.frame = frame
        except Exception as error:
            self.events.put(("error", None, str(error), ""))
        finally:
            if camera:
                camera.release()

    def process(self, frame):
        now, faces = time.time(), []
        for (x, y, w, h), face in self.engine.detect(frame):
            key, score = self.engine.recognize(face)
            person = self.people.get(key)
            color = (40, 220, 40) if person else (60, 60, 220)
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
            cv2.putText(frame, person[1] if person else "Unknown", (x, max(y - 8, 15)), 0, 0.6, color, 2)
            faces.append((person, face, score))
            if not person and not self.challenge:
                self.emit("Unknown face", status="Not verified")
        state = dict(IDLE)
        if len(faces) > 1:
            self.fail("More than one face")
            state.update(recognition="Several faces: one person at a time, please.", liveness="Face detected")
            self.state = state
            return
        person, face, score = faces[0] if faces else (None, None, None)
        pid = person[0] if person else None
        self.streak = (pid, self.streak[1] + 1 if pid == self.streak[0] else 1)
        if face is not None:
            state.update(liveness="Face detected", crop=face,
                         recognition="Recognized" if person else "Unknown Person – Not Registered.")
            if person:
                state.update(pid=pid, score=score)
        if self.active and not self.challenge and pid and self.streak[1] >= 5 and now >= self.cool:
            if pid in self.done:
                self.emit("Already marked", *person, "Present", every=15)
            else:
                self.target, self.challenge = person, Challenge(now)
                self.seen = self.born = now
                self.note = ""
                self.emit("Recognition successful", *person, "Pending", every=0)
        if self.challenge:
            self.verify(frame, now, pid, state)
        if now < self.cool:  # keep the result visible briefly
            state["liveness"] = self.note
        self.state = state

    def verify(self, frame, now, pid, state):
        if now > self.challenge.deadline:
            return self.fail("Time ran out")
        if pid and pid != self.target[0] and self.streak[1] >= 3:
            return self.fail("Face changed")
        values = self.landmarks.measure(frame)  # tracks turned heads better than Haar
        if values is None:
            if now - self.seen > 1:
                self.fail("Face lost")
            return
        self.seen = now
        if not self.passed:
            self.passed = self.challenge.update(*values)
        text = "Now look straight ahead." if self.passed else f"Please {TEXT[self.challenge.kind].lower()}."
        text = text.replace("your left", "your LEFT").replace("your right", "your RIGHT")
        state.update(challenge=text, pid=self.target[0], recognition="Recognized",
                     liveness="Challenge generated" if now - self.born < 1 else "Verification in progress")
        # the same identity must be seen again after the action
        if self.passed and pid == self.target[0] and self.streak[1] >= 3:
            self.done.add(pid)
            self.events.put(("verified", *self.target, "Verified"))
            self.challenge, self.passed = None, False
            self.cool, self.note = now + 2, "Verification successful"


class LiveApp(Dashboard):
    worker = poller = landmarks = None

    def build_pages(self):
        super().build_pages()
        self.sessions = Sessions(self.db)
        opened = self.sessions.open_session()
        self.sid = opened[0] if opened else None
        page = self.pages["Live Attendance"]
        for child in page.winfo_children():
            child.destroy()
        self.feeds = self.feeds[:1]  # the old live feed was just removed
        page.grid_rowconfigure(0, weight=0)
        page.grid_rowconfigure(2, weight=1)

        setup = card(page, row=0, column=0, columnspan=2)
        setup.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="f")
        self.entries = []
        for i, hint in enumerate(["Class / Section", "Subject", "Teacher name", "Date"]):
            label(setup, hint, 11, color=MUTED).grid(row=0, column=i, padx=10, pady=(6, 0), sticky="w")
            if i < 2:
                box = ctk.CTkComboBox(setup, values=self.sessions.used(("class", "subject")[i]) or [""])
                box.set("")
            else:
                box = ctk.CTkEntry(setup)
            box.grid(row=1, column=i, padx=10, sticky="ew")
            self.entries.append(box)
        self.entries[3].insert(0, date.today().isoformat())
        self.entries[3].configure(state="disabled")
        self.session_label = label(setup, "", 12, "bold")
        self.session_label.grid(row=2, column=0, columnspan=2, padx=10, pady=8, sticky="w")
        button(setup, "Start Attendance Session", self.start_session, PURPLE).grid(row=2, column=2, padx=10, pady=8, sticky="ew")
        button(setup, "End Attendance Session", self.end_session, RED).grid(row=2, column=3, padx=10, pady=8, sticky="ew")

        stats = ctk.CTkFrame(page, fg_color="transparent")
        stats.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.counts = []
        for i, (title, color) in enumerate([("Registered students", BLUE), ("Students recognized", PURPLE),
                                            ("Students present", GREEN), ("Unknown faces", RED)]):
            stats.grid_columnconfigure(i, weight=1, uniform="s")
            box = card(stats, row=0, column=i)
            value = label(box, "0", 22, "bold", color)
            value.pack(side="left", padx=(14, 8), pady=4)
            label(box, title, 11, color=MUTED).pack(side="left")
            self.counts.append(value)

        view = card(page, row=2, column=0)
        self.header = tk.Label(view, text="○ Camera stopped", bg="#101a3a", fg=WHITE, anchor="w", padx=12, pady=6)
        self.header.pack(fill="x", padx=10, pady=(10, 0))
        controls = ctk.CTkFrame(view, fg_color="transparent")
        controls.pack(side="bottom", fill="x", padx=10, pady=8)
        button(controls, "Start Camera", self.start_live).pack(side="left", padx=4)
        button(controls, "Stop Camera", self.stop, MUTED).pack(side="left", padx=4)
        stage = tk.Frame(view, bg="#dfe3ee")
        stage.pack(fill="both", expand=True, padx=10)
        stage.pack_propagate(False)
        self.video = tk.Label(stage, bg="#dfe3ee", fg="#17203d", text=STOPPED,
                              compound="center", wraplength=360, font=("Segoe UI", 12))
        self.video.pack(fill="both", expand=True)

        side = ctk.CTkScrollableFrame(page, width=270, fg_color="transparent")
        side.grid(row=2, column=1, sticky="nsew")

        def panel(title):
            box = card(side)
            box.pack(fill="x", pady=4)
            label(box, title, 14, "bold").pack(anchor="w", padx=12, pady=(8, 2))
            return box

        def text(box):
            item = label(box, "", 12)
            item.configure(justify="left", wraplength=240)
            item.pack(anchor="w", padx=12, pady=(0, 8))
            return item

        student = panel("Detected student")
        self.face = tk.Label(student, bg=WHITE)
        self.face.pack()
        self.info = text(student)
        self.live_info = text(panel("Liveness verification"))
        activity = panel("Recent activity")
        self.filter = ctk.CTkOptionMenu(activity, values=["All", *COLORS], command=lambda _: self.show_events())
        self.filter.pack(fill="x", padx=12)
        self.events_box = ctk.CTkTextbox(activity, height=220, wrap="word", state="disabled")
        self.events_box.pack(fill="x", padx=8, pady=8)
        for name, color in COLORS.items():
            self.events_box.tag_config(name, foreground=color)
        self.render(IDLE)
        self.show_events()

    def render(self, state):
        """Redraw the student and liveness cards from the latest frame only."""
        pid, crop = state["pid"], state["crop"]
        lines = [state["recognition"]]
        if pid:
            name = dict(self.db.people().values()).get(pid, "?")
            session = self.sessions.open_session()
            present = session and pid in self.sessions.present(session[0])
            lines = [f"Name: {name}", f"ID: {pid}", f"Recognition: {state['recognition']}",
                     f"Match score: {state['score'] if state['score'] is not None else '-'} (not a probability)",
                     f"Liveness: {state['liveness']}",
                     "Attendance: " + ("Present" if present else "Not marked" if session else "No session (preview)")]
        self.info.configure(text="\n".join(lines))
        self.live_info.configure(text=f"{state['liveness']}\n{state['challenge']}".strip())
        if crop is None:
            self.face.configure(image="")
            self.face.image = None
        else:
            photo = ImageTk.PhotoImage(Image.fromarray(crop).resize((80, 80)))
            self.face.configure(image=photo)
            self.face.image = photo

    def show_events(self):
        self.events_box.configure(state="normal")
        self.events_box.delete("1.0", "end")
        wanted = self.filter.get()
        for when, pid, name, event, status in self.sessions.events(self.sid):
            if wanted in ("All", event):
                self.events_box.insert("end", f"{when}  {event}\n{name} · ID {pid} · {status}\n\n", (event,))
        self.events_box.configure(state="disabled")

    # ---------- admin and sessions ----------
    def ask(self, prompt):
        return simpledialog.askstring("Administrator", prompt, show="*", parent=self)

    def authorised(self):
        if not self.sessions.has_admin():
            first = self.ask("Create an administrator password (6+ characters)")
            if not first or len(first) < 6 or first != self.ask("Repeat the password"):
                messagebox.showwarning("Password", "Too short or did not match.")
                return False
            self.sessions.set_password(first)
            return True
        password = self.ask("Administrator password")
        if password and self.sessions.check(password):
            return True
        if password is not None:
            messagebox.showerror("Access denied", "Wrong password.")
        return False

    def start_session(self):
        if self.sessions.open_session():
            messagebox.showinfo("Session open", "Press Start Camera to resume, or end it first.")
            return
        values = [e.get().strip() for e in self.entries]
        values[3] = date.today().isoformat()
        if not all(values):
            messagebox.showwarning("Check details", "Enter class, subject and teacher name.")
        elif not self.db.people():
            messagebox.showwarning("No students", "Register students first.")
        elif self.load_model() and self.authorised():
            self.sessions.start(*values)
            self.sid = self.sessions.open_session()[0]
            self.show_events()
            self.launch()

    def load_model(self):
        try:
            self.landmarks = self.landmarks or Landmarks()
            return True
        except Exception as error:
            messagebox.showerror("Liveness unavailable", str(error))
            return False

    def start_live(self):
        """Preview without a session; resume attendance if today's session is open."""
        session = self.sessions.open_session()
        if session and session[4] == date.today().isoformat():
            if self.load_model() and self.authorised():
                self.launch()
        else:
            if session:
                messagebox.showwarning("Old session", "End the earlier day's session. Preview only.")
            self.launch(active=False)

    def launch(self, active=True):
        self.stop()
        done = self.sessions.present(self.sid) if active else ()
        self.worker = Worker(self.engine, self.landmarks, self.db.people(), done, active)
        self.header.config(text="◌ Loading camera…")
        self.video.config(text="Loading camera…")
        self.worker.start()
        self.poll()

    def poll(self):
        worker = self.worker
        if not worker:
            return
        while not worker.events.empty():
            self.handle(*worker.events.get())
            if worker is not self.worker:
                return
        if worker.frame is not None:
            self.video.config(text="")
            self.show(worker.frame)
            self.header.config(text="● Camera connected: " +
                               ("attendance active" if worker.active else "preview only, not recording"))
            self.render(worker.state)
        self.poller = self.after(60, self.poll)

    def handle(self, event, pid, name, status):
        if event == "error":
            self.stop()
            messagebox.showerror("Camera", name)
            return
        session = self.sessions.open_session()
        if not session:
            return
        if event == "verified":
            new = self.sessions.mark(session[0], pid, name)
            event, status = ("Attendance marked" if new else "Already marked"), "Verified"
            self.log(f"{name} ({pid}): " + ("attendance marked." if new else "already marked today."))
        self.sessions.add_event(session[0], pid, name, event, status)
        self.show_events()
        self.update_info()

    def update_info(self):
        session = self.sessions.open_session()
        events = self.sessions.events(self.sid)
        seen = {e[1] for e in events if e[3] in ("Recognition successful", "Attendance marked", "Already marked")}
        values = [len(self.db.people()), len(seen), len(self.sessions.present(self.sid)),
                  sum(e[3] == "Unknown face" for e in events)]
        for widget, value in zip(self.counts, values):
            widget.configure(text=str(value))
        self.session_label.configure(
            text=f"● Session active: {session[1]} · {session[2]} · {session[3]}" if session
            else "○ No active session", text_color=GREEN if session else MUTED)

    def end_session(self):
        session = self.sessions.open_session()
        if not session:
            messagebox.showinfo("No session", "There is no open session.")
            return
        if not messagebox.askyesno("End session", "End this session and calculate absences?"):
            return
        if not self.authorised():
            return
        self.stop()
        present, absent, percent = self.sessions.end(session[0])
        self.update_info()
        summary = (f"{session[1]} · {session[2]}\nPresent: {present}\nAbsent: {absent}\n"
                   f"Attendance: {percent}%\n\nSave the session CSV?")
        if messagebox.askyesno("Session summary", summary):
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
            if path:
                try:
                    with open(path, "w", newline="", encoding="utf-8-sig") as f:
                        out = csv.writer(f)
                        out.writerow(["Student ID", "Name", "Date", "Time", "Class", "Subject",
                                      "Session ID", "Verification"])
                        out.writerows(self.sessions.rows(session[0]))
                except OSError as error:
                    messagebox.showerror("Export failed", str(error))

    # ---------- integration with the existing app ----------
    def stop(self):
        if self.worker:
            self.worker.quit.set()
            self.worker.join(timeout=3)
            self.worker = None
            if self.poller:
                self.after_cancel(self.poller)
        super().stop()
        if hasattr(self, "counts"):
            self.header.config(text="○ Camera stopped")
            self.video.config(text=STOPPED)
            self.render(IDLE)
            self.update_info()

    def tick(self):
        super().tick()
        if self.worker:
            self.status.configure(text="● Camera on", text_color=GREEN)

    def go(self, name):
        super().go(name)
        if name == "Live Attendance":
            self.update_info()

    def quick_start(self):
        self.go("Live Attendance")  # marking now requires a session

    def recognize_file(self):
        messagebox.showinfo("Use a session", "Attendance is marked only in a live session.")

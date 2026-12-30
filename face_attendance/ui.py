"""Dashboard interface. All camera, registration and delete logic is inherited from app.App."""
import csv
import re
import sys
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

import vision
from app import App
from database import COLUMNS, DATA

NAVY, BG, WHITE, LINE = "#101a3a", "#f3f5fa", "#ffffff", "#e3e7f0"
INK, MUTED, BLUE, PURPLE = "#17203d", "#6b7390", "#3b66f5", "#7c4dff"
PAGES = [("▦", "Dashboard"), ("＋", "Register Person"), ("◉", "Live Attendance"),
         ("☺", "Manage Students"), ("☰", "Attendance Records"),
         ("▥", "Reports"), ("⚙", "Settings")]


WIN = sys.platform == "win32"
# Windows icon font, with plain symbols elsewhere
ICONS = {k: (w if WIN else o) for k, w, o in [
    ("home", "\ue80f", "▦"), ("add", "\ue8fa", "＋"), ("camera", "\ue722", "◉"),
    ("people", "\ue716", "☺"), ("list", "\uea37", "☰"), ("chart", "\ue9d2", "▥"),
    ("settings", "\ue713", "⚙"), ("check", "\ue73e", "✓"), ("cross", "\ue711", "✕")]}
KEYS = ["home", "add", "camera", "people", "list", "chart", "settings"]


def icon(parent, key, color, size=18, **kw):
    face = ctk.CTkFont("Segoe MDL2 Assets" if WIN else "Segoe UI", size)
    return ctk.CTkLabel(parent, text=ICONS[key], font=face, text_color=color, width=34, **kw)


def font(size=13, weight="normal"):
    return ctk.CTkFont("Segoe UI", size, weight)


def card(parent, **grid):
    box = ctk.CTkFrame(parent, fg_color=WHITE, corner_radius=14, border_width=1, border_color=LINE)
    if grid:
        box.grid(padx=7, pady=7, sticky="nsew", **grid)
    return box


def label(parent, text, size=13, weight="normal", color=INK):
    return ctk.CTkLabel(parent, text=text, font=font(size, weight), text_color=color, anchor="w")


def button(parent, text, command, color=BLUE):
    return ctk.CTkButton(parent, text=text, command=command, height=38, corner_radius=9,
                         fg_color=color, hover_color="#2b3a75", font=font(13, "bold"))


def table(parent, columns):
    tree = ttk.Treeview(parent, columns=columns, show="headings")
    for column in columns:
        tree.heading(column, text=column, anchor="w")
        tree.column(column, width=110)
    tree.pack(fill="both", expand=True, padx=14, pady=10)
    return tree


def fill(tree, rows):
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=row)


class Dashboard(App):
    def build_ui(self):
        ctk.set_appearance_mode("light")
        self.geometry("1280x760")
        self.minsize(1040, 640)
        if WIN:
            self.after(100, lambda: self.state("zoomed"))
        self.activity, self.current, self.feeds = [], None, []
        self.period, self.known, self.shown_day = "Daily", {}, date.today()
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", rowheight=32, borderwidth=0, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", background=BG, relief="flat", font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[("selected", BLUE)])

        side = ctk.CTkFrame(self, width=232, corner_radius=0, fg_color=NAVY)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill="x", padx=16, pady=(22, 26))
        icon(brand, "camera", WHITE, 20, fg_color=PURPLE, corner_radius=10, height=40).pack(side="left")
        label(brand, "FaceAttend", 20, "bold", WHITE).pack(side="left", padx=10)
        self.nav = {}
        for key, (_, name) in zip(KEYS, PAGES):
            row = ctk.CTkFrame(side, fg_color="transparent")
            row.pack(fill="x", pady=3)
            marker = ctk.CTkFrame(row, width=4, height=30, corner_radius=2, fg_color=NAVY)
            marker.pack(side="left")
            item = ctk.CTkFrame(row, height=44, corner_radius=10, fg_color=NAVY)
            item.pack(side="left", fill="x", expand=True, padx=(8, 12))
            parts = [item, icon(item, key, "#b9c2e6", 16), label(item, name, 14, color=WHITE)]
            parts[1].pack(side="left", padx=(6, 4), pady=8)
            parts[2].pack(side="left", pady=8)
            for part in parts:
                part.configure(cursor="hand2")
                part.bind("<Button-1>", lambda e, n=name: self.go(n))
                part.bind("<Enter>", lambda e, n=name: self.paint(n, True))
                part.bind("<Leave>", lambda e, n=name: self.paint(n))
            self.nav[name] = (item, marker)

        top = ctk.CTkFrame(self, height=64, corner_radius=0, fg_color=WHITE)
        top.pack(fill="x")
        self.heading = label(top, "", 20, "bold")
        self.heading.pack(side="left", padx=22, pady=16)
        label(top, "● Admin", 13, "bold", PURPLE).pack(side="right", padx=22)
        self.clock = label(top, "", color=MUTED)
        self.clock.pack(side="right")
        self.status = label(top, "", color=MUTED)
        self.status.pack(side="right", padx=22)

        body = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        body.pack(fill="both", expand=True)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        self.pages = {}
        for _, name in PAGES:
            page = ctk.CTkFrame(body, fg_color=BG)
            page.grid(row=0, column=0, sticky="nsew", padx=12, pady=10)
            self.pages[name] = page
        self.build_pages()
        self.go("Dashboard")
        self.tick()

    def build_pages(self):
        home = self.pages["Dashboard"]
        home.grid_columnconfigure(tuple(range(12)), weight=1, uniform="col")
        home.grid_rowconfigure(1, weight=1)
        self.stats, self.notes = [], []
        for i, (title, key, color, tint) in enumerate([
                ("Total registered", "people", BLUE, "#eaf0ff"),
                ("Present today", "check", "#15975a", "#e7f7ef"),
                ("Absent today", "cross", "#d64560", "#fdecef"),
                ("Attendance rate", "chart", PURPLE, "#f1ebff")]):
            box = card(home, row=0, column=i * 3, columnspan=3)
            box.configure(fg_color=tint, border_color=tint)
            box.grid_columnconfigure(0, weight=1)
            label(box, title, 12, color=MUTED).grid(row=0, column=0, columnspan=2, padx=14, pady=(12, 0), sticky="w")
            value = label(box, "0", 30, "bold")
            value.grid(row=1, column=0, padx=14, sticky="w")
            icon(box, key, WHITE, 16, fg_color=color, corner_radius=10, height=34).grid(row=1, column=1, padx=(0, 12))
            note = label(box, "", 11, color=color)
            note.grid(row=2, column=0, columnspan=2, padx=14, pady=(0, 10), sticky="w")
            self.stats.append(value)
            self.notes.append(note)
        chart = card(home, row=1, column=0, columnspan=8)
        head = ctk.CTkFrame(chart, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 0))
        label(head, "Attendance analytics", 15, "bold").pack(side="left")
        picker = ctk.CTkSegmentedButton(head, values=["Daily", "Weekly", "Monthly"],
                                        selected_color=BLUE, command=self.set_period)
        picker.set("Daily")
        picker.pack(side="right")
        self.home_chart = self.canvas(chart)
        recent = card(home, row=1, column=8, columnspan=4)
        label(recent, "Recent activity", 15, "bold").pack(anchor="w", padx=16, pady=(14, 0))
        self.feed(recent)
        for i, (title, key, color, command) in enumerate([
                ("Register person", "add", BLUE, lambda: self.go("Register Person")),
                ("Start attendance", "camera", PURPLE, self.quick_start),
                ("View records", "list", BLUE, lambda: self.go("Attendance Records")),
                ("Generate report", "chart", PURPLE, self.export_report)]):
            box = card(home, row=2, column=i * 3, columnspan=3)
            parts = [box, icon(box, key, color, 20), label(box, title, 13, "bold")]
            parts[1].pack(side="left", padx=(12, 6), pady=14)
            parts[2].pack(side="left")
            for part in parts:
                part.configure(cursor="hand2")
                part.bind("<Button-1>", lambda e, c=command: c())
                part.bind("<Enter>", lambda e, b=box, c=color: b.configure(border_color=c))
                part.bind("<Leave>", lambda e, b=box: b.configure(border_color=LINE))

        form = card(self.pages["Register Person"])
        form.pack(anchor="n", pady=20, ipadx=20, ipady=12)
        label(form, "New registration", 18, "bold").pack(anchor="w", padx=24, pady=16)
        self.pid_box = ctk.CTkEntry(form, placeholder_text="Person ID, e.g. S101", width=420, height=40)
        self.name_box = ctk.CTkEntry(form, placeholder_text="Full name", width=420, height=40)
        self.pid_box.pack(padx=24, pady=5)
        self.name_box.pack(padx=24, pady=5)
        self.consent = tk.BooleanVar()
        ctk.CTkCheckBox(form, text="This person gave informed consent", variable=self.consent,
                        font=font()).pack(anchor="w", padx=24, pady=12)
        button(form, "Register with webcam", self.register_webcam).pack(fill="x", padx=24, pady=4)
        button(form, "Register by uploading photos", self.register_files, PURPLE).pack(fill="x", padx=24, pady=4)

        live = self.pages["Live Attendance"]
        live.grid_rowconfigure(0, weight=1)
        live.grid_columnconfigure(0, weight=1)
        view = card(live, row=0, column=0)
        self.header = tk.Label(view, text="Camera stopped", bg=NAVY, fg=WHITE, anchor="w",
                               padx=12, pady=8, font=("Segoe UI", 11, "bold"))
        self.header.pack(fill="x", padx=10, pady=(10, 0))
        controls = ctk.CTkFrame(view, fg_color="transparent")
        controls.pack(side="bottom", fill="x", padx=10, pady=10)
        for text, command, color in [("▶ Start Camera", self.start_attendance, BLUE),
                                     ("■ Stop Camera", self.stop, "#d64560"),
                                     ("Recognize image", self.recognize_file, PURPLE)]:
            button(controls, text, command, color).pack(side="left", padx=4)
        stage = tk.Frame(view, bg="#dfe3ee")
        stage.pack(fill="both", expand=True, padx=10)
        stage.pack_propagate(False)
        self.video = tk.Label(stage, bg="#dfe3ee")
        self.video.pack(fill="both", expand=True)
        panel = card(live, row=0, column=1)
        self.who = label(panel, "Name: -\nID: -\nRecognition: -\nAttendance: -", 14)
        self.who.configure(justify="left", width=250)
        self.who.pack(anchor="w", padx=16, pady=16)
        label(panel, "Recent activity", 15, "bold").pack(anchor="w", padx=14)
        self.feed(panel)

        people = card(self.pages["Manage Students"])
        people.pack(fill="both", expand=True)
        self.people_query = self.search(people, "Search ID or name")
        self.people_table = table(people, ("Person ID", "Name"))
        row = ctk.CTkFrame(people, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(0, 12))
        button(row, "View details", self.view_person).pack(side="left")
        button(row, "Delete person", self.delete_selected, "#d64560").pack(side="right")

        records = card(self.pages["Attendance Records"])
        records.pack(fill="both", expand=True)
        filters = ctk.CTkFrame(records, fg_color="transparent")
        filters.pack(fill="x")
        self.record_query = self.search(filters, "Search ID or name", side="left")
        self.day = self.search(filters, "YYYY-MM-DD (blank = all)", side="left")
        self.day.set(date.today().isoformat())
        self.kind = ctk.CTkOptionMenu(filters, values=["All", "Present", "Absent"],
                                      command=lambda _: self.refresh())
        self.kind.pack(side="left", padx=8)
        button(filters, "Export CSV", self.export).pack(side="right", padx=14)
        self.record_table = table(records, (*COLUMNS, "Status"))

        report = card(self.pages["Reports"])
        report.pack(fill="both", expand=True)
        label(report, "Attendance trend (period set on Dashboard)", 15, "bold").pack(anchor="w", padx=18, pady=(14, 0))
        self.report_chart = self.canvas(report)
        button(report, "Export report CSV", self.export_report).pack(side="bottom", anchor="e", padx=14, pady=10)
        self.report_table = table(report, ("Person ID", "Name", "Days present"))

        settings = card(self.pages["Settings"])
        settings.pack(fill="x")
        method = "LBPH" if self.engine.use_lbph else "Template matching (fallback)"
        label(settings, f"Recognition: {method}\nData folder: {DATA}").pack(anchor="w", padx=20, pady=18)
        if self.engine.use_lbph:
            note = label(settings, f"Match strictness: {vision.LBPH_LIMIT} (lower is stricter, this session only)")
            note.pack(anchor="w", padx=20)

            def strictness(value):
                vision.LBPH_LIMIT = int(value)
                note.configure(text=f"Match strictness: {int(value)} (lower is stricter, this session only)")
            slider = ctk.CTkSlider(settings, from_=40, to=90, command=strictness)
            slider.set(vision.LBPH_LIMIT)
            slider.pack(anchor="w", padx=20, pady=(4, 20))

    # ---------- helpers ----------
    def search(self, parent, hint, side="top"):
        value = tk.StringVar()
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.pack(side=side, anchor="w", padx=14, pady=10)
        label(box, hint, 11, color=MUTED).pack(anchor="w")
        ctk.CTkEntry(box, textvariable=value, width=240, height=36).pack()
        value.trace_add("write", lambda *_: self.refresh())
        return value

    def textbox(self, parent):
        box = ctk.CTkTextbox(parent, width=240, fg_color=BG, font=font(12), wrap="word", state="disabled")
        box.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        return box

    def canvas(self, parent):
        chart = tk.Canvas(parent, bg=WHITE, height=120, highlightthickness=0)
        chart.pack(fill="both", expand=True, padx=14, pady=10)
        chart.bind("<Configure>", lambda _: self.draw(chart))
        return chart

    def set_period(self, value):
        self.period = value
        self.refresh()

    def buckets(self):
        """(label, start, end) for each bar; end is exclusive."""
        today, out = date.today(), []
        for i in range(6 if self.period == "Monthly" else 7, 0, -1):
            back = i - 1
            if self.period == "Daily":
                start = today - timedelta(days=back)
                out.append((start.strftime("%a %d"), start, start + timedelta(days=1)))
            elif self.period == "Weekly":
                start = today - timedelta(days=today.weekday() + 7 * back)
                out.append((start.strftime("%d %b"), start, start + timedelta(days=7)))
            else:
                month = today.year * 12 + today.month - 1 - back
                start = date(month // 12, month % 12 + 1, 1)
                end = date((month + 1) // 12, (month + 1) % 12 + 1, 1)
                out.append((start.strftime("%b %y"), start, end))
        return out

    def draw(self, chart):
        chart.delete("all")
        width, height = chart.winfo_width(), chart.winfo_height()
        if width < 100 or height < 80:
            return
        days = [r[2] for r in self.db.records()]
        data = [(t, sum(a.isoformat() <= d < b.isoformat() for d in days))
                for t, a, b in self.buckets()]
        top = max(max(c for _, c in data), 4)
        top += -top % 4  # whole-number gridlines
        left, base, roof = 46, height - 42, 16
        for k in range(5):
            y = base - (base - roof) * k / 4
            chart.create_line(left, y, width - 8, y, fill=LINE)
            chart.create_text(left - 8, y, text=str(top * k // 4), fill=MUTED, anchor="e")
        chart.create_text(12, (base + roof) / 2, text="Check-ins", angle=90, fill=MUTED)
        x_title = {"Daily": "Day", "Weekly": "Week starting", "Monthly": "Month"}[self.period]
        chart.create_text((width + left) / 2, height - 8, text=x_title, fill=MUTED)
        step = (width - left - 8) / len(data)
        for i, (text, count) in enumerate(data):
            x, half = left + step * (i + .5), min(step * .28, 24)
            y = base - (base - roof) * count / top
            chart.create_text(x, base + 12, text=text, fill=MUTED)
            tag = f"bar{i}"
            if count:
                chart.create_rectangle(x - half, y, x + half, base, fill=BLUE, width=0, tags=tag)

            def tip(event, t=text, c=count, x=x, y=y):
                chart.delete("tip")
                x = min(max(x, 80), width - 80)
                item = chart.create_text(x, max(y - 14, 10), text=f"{t}: {c} check-in(s)", fill=WHITE, tags="tip")
                x1, y1, x2, y2 = chart.bbox(item)
                chart.create_rectangle(x1 - 6, y1 - 3, x2 + 6, y2 + 3, fill=NAVY, width=0, tags="tip")
                chart.tag_raise(item)
            chart.tag_bind(tag, "<Enter>", tip)
            chart.tag_bind(tag, "<Leave>", lambda e: chart.delete("tip"))

    def paint(self, name, hover=False):
        item, marker = self.nav[name]
        active = name == self.current
        item.configure(fg_color="#2a3a78" if active else "#1b2858" if hover else NAVY)
        marker.configure(fg_color=PURPLE if active else NAVY)

    def quick_start(self):
        self.go("Live Attendance")
        self.start_attendance()

    def export_report(self):
        rows = self.db.records()
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile=f"report_{date.today()}.csv")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["Person ID", "Name", "Days present"])
                writer.writerows((p, n, sum(r[0] == p for r in rows))
                                 for p, n in sorted(self.db.people().values()))
            messagebox.showinfo("Report saved", path)
        except OSError as error:
            messagebox.showerror("Export failed", str(error))

    def go(self, name):
        if self.current == "Live Attendance" and name != self.current:
            self.stop()  # never leave the camera running unseen
        self.current = name
        self.pages[name].tkraise()
        self.heading.configure(text=name)
        for key in self.nav:
            self.paint(key)
        self.refresh()

    def tick(self):
        self.clock.configure(text=datetime.now().strftime("%a %d %b %Y, %H:%M:%S"))
        self.status.configure(text="● Camera on" if self.camera else "○ Camera off",
                              text_color="#15975a" if self.camera else MUTED)
        if date.today() != self.shown_day:
            self.shown_day = date.today()
            self.refresh()
        self.after(1000, self.tick)

    def record_rows(self):
        day, kind = self.day.get().strip(), self.kind.get()
        query = self.record_query.get().strip().lower()
        rows = [(*r, "Present") for r in self.db.records() if not day or r[2] == day]
        try:
            past = datetime.strptime(day, "%Y-%m-%d").date() <= date.today()
        except ValueError:
            past = False
        if past:  # absent = currently registered, with no entry on that day
            here = {r[0] for r in rows}
            rows += [(p, n, day, "-", "Absent") for p, n in self.db.people().values() if p not in here]
        return [r for r in rows if (kind == "All" or r[4] == kind)
                and (query in r[0].lower() or query in r[1].lower())]

    def refresh(self):
        if not hasattr(self, "report_table"):
            return
        people = sorted(self.db.people().values())
        rows = self.db.records()
        today = date.today().isoformat()
        present = len({r[0] for r in rows if r[2] == today} & {p for p, _ in people})
        total = len(people)
        values = [total, present, total - present, f"{round(100 * present / total) if total else 0}%"]
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        before = sum(r[2] == yesterday for r in rows)
        here = sum(r[2] == today for r in rows)
        trend = f"{here - before:+d} vs yesterday" if before else "No data yesterday"
        notes = ["Enrolled", trend, "Not checked in", f"{present} of {total}"]
        for widget, value, note, text in zip(self.stats, values, self.notes, notes):
            widget.configure(text=str(value))
            note.configure(text=text)
        query = self.people_query.get().lower()
        fill(self.people_table, [p for p in people if query in f"{p[0]} {p[1]}".lower()])
        fill(self.record_table, self.record_rows())
        fill(self.report_table, [(p, n, sum(r[0] == p for r in rows)) for p, n in people])
        self.draw(self.home_chart)
        self.draw(self.report_chart)

    # ---------- actions ----------
    def feed(self, parent):
        box = ctk.CTkScrollableFrame(parent, fg_color="transparent", width=200, height=100)
        box.pack(fill="both", expand=True, padx=6, pady=8)
        self.feeds.append(box)
        if not self.activity:  # start with real history from the database
            for pid, name, day, clock in self.db.records()[:25]:
                self.activity.append((name, pid, "Attendance marked", f"{day} {clock[:5]}"))
        self.show_feed()

    def show_feed(self):
        colors = {"Attendance marked": "#15975a", "Already marked today": "#d98a0b",
                  "Person registered": BLUE, "Person deleted": "#d64560"}
        for box in self.feeds:
            for child in box.winfo_children():
                child.destroy()
            if not self.activity:
                label(box, "No activity yet", color=MUTED).pack(pady=20)
            for name, pid, kind, when in self.activity[:25]:
                row = ctk.CTkFrame(box, fg_color=BG, corner_radius=10)
                row.pack(fill="x", pady=3)
                color = colors.get(kind, MUTED)
                label(row, "●", 14, color=color).pack(side="left", anchor="n", padx=8, pady=4)
                title = f"{name}  (ID {pid})" if pid else "System"
                label(row, title, 12, "bold").pack(anchor="w")
                label(row, kind, 11, color=color).pack(anchor="w")
                label(row, when, 10, color=MUTED).pack(anchor="w", pady=(0, 4))

    def log(self, text):
        self.known.update(dict(self.db.people().values()))
        name, pid, kind = "", "", text
        found = re.match(r"(?:Registered )?(.+) \((\S+)\)[:,] (.*)", text)
        deleted = re.match(r"Deleted registration (\S+)\.", text)
        if found:
            name, pid, rest = found.groups()
            kind = ("Person registered" if text.startswith("Registered")
                    else "Already marked today" if "already" in rest else "Attendance marked")
        elif deleted:
            pid = deleted.group(1)
            name, kind = self.known.get(pid, "Unknown"), "Person deleted"
        self.activity.insert(0, (name, pid, kind, f"{datetime.now():%Y-%m-%d %H:%M}"))
        self.show_feed()
        self.refresh()

    def register_webcam(self):
        super().register_webcam()
        if self.capture:
            capture, self.capture = self.capture, None  # keep it while switching page
            self.current = None
            self.go("Live Attendance")
            self.capture = capture

    def annotate(self, frame, found, live):
        matches = super().annotate(frame, found, live)
        text = "Name: -\nID: -\nRecognition: " + ("Unknown" if found else "No face") + "\nAttendance: -"
        if matches:
            pid, name = matches[-1]
            today = date.today().isoformat()
            marked = any(r[0] == pid and r[2] == today for r in self.db.records(pid))
            text = (f"Name: {name}\nID: {pid}\nRecognition: Recognized\n"
                    f"Attendance: {'Present' if marked else 'Verifying' if live else 'Not marked'}")
        self.who.configure(text=text)
        return matches

    def view_person(self):
        chosen = self.people_table.selection()
        if not chosen:
            messagebox.showinfo("Select a person", "Select a row first.")
            return
        pid, name = self.row_person(chosen[0])
        images = len(list((DATA / "faces" / pid).glob("*.png")))
        days = sum(r[0] == pid for r in self.db.records())
        messagebox.showinfo(name, f"ID: {pid}\nFace images: {images}\nDays present: {days}")

    def row_person(self, item):
        """Read IDs from the database: Treeview would turn 007 into 7."""
        query = self.people_query.get().lower()
        shown = [p for p in sorted(self.db.people().values()) if query in f"{p[0]} {p[1]}".lower()]
        return shown[self.people_table.index(item)]

    def delete_person(self):
        self.known.update(dict(self.db.people().values()))
        super().delete_person()

    def delete_selected(self):
        chosen = self.people_table.selection()
        if not chosen:
            messagebox.showinfo("Select a person", "Select a row first.")
            return
        pid = self.row_person(chosen[0])[0]
        self.pid_box.delete(0, "end")
        self.pid_box.insert(0, pid)
        self.delete_person()  # asks for confirmation
        self.pid_box.delete(0, "end")
        self.refresh()

    def export(self):
        rows = self.record_rows()
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                csv.writer(f).writerows([[*COLUMNS, "Status"], *rows])
            messagebox.showinfo("Exported", path)
        except OSError as error:
            messagebox.showerror("Export failed", str(error))

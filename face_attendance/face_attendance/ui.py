"""Dashboard interface. All camera, registration and delete logic is inherited from app.App."""
import csv
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk  # type: ignore  # Pylance: dependency is provided by the project environment

import vision
from app import App
from database import COLUMNS, DATA

NAVY, BG, WHITE, LINE = "#101a3a", "#f3f5fa", "#ffffff", "#e3e7f0"
INK, MUTED, BLUE, PURPLE = "#17203d", "#6b7390", "#3b66f5", "#7c4dff"
PAGES = [("▦", "Dashboard"), ("＋", "Register Person"), ("◉", "Live Attendance"),
         ("☺", "Manage Students"), ("☰", "Attendance Records"),
         ("▥", "Reports"), ("⚙", "Settings")]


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
        self.minsize(1100, 680)
        self.activity, self.current = [], None
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", rowheight=32, borderwidth=0, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", background=BG, relief="flat", font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[("selected", BLUE)])

        side = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=NAVY)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        label(side, "◈ FaceAttend", 20, "bold", WHITE).pack(anchor="w", padx=20, pady=24)
        self.nav = {}
        for icon, name in PAGES:
            item = ctk.CTkButton(side, text=f" {icon}   {name}", anchor="w", height=42,
                                 fg_color="transparent", hover_color="#22305f", font=font(14),
                                 command=lambda n=name: self.go(n))
            item.pack(fill="x", padx=12, pady=2)
            self.nav[name] = item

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
        home.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="stat")
        home.grid_rowconfigure(1, weight=1)
        self.stats = []
        for i, title in enumerate(["Registered", "Present today", "Absent today", "Attendance"]):
            box = card(home, row=0, column=i)
            label(box, title, color=MUTED).pack(anchor="w", padx=18, pady=(14, 0))
            value = label(box, "0", 30, "bold", (BLUE, PURPLE)[i % 2])
            value.pack(anchor="w", padx=18, pady=(0, 12))
            self.stats.append(value)
        chart = card(home, row=1, column=0, columnspan=3)
        label(chart, "Last 7 days", 15, "bold").pack(anchor="w", padx=18, pady=(14, 0))
        self.home_chart = self.canvas(chart)
        recent = card(home, row=1, column=3)
        label(recent, "Recent activity", 15, "bold").pack(anchor="w", padx=14, pady=(14, 4))
        self.home_log = self.textbox(recent)
        quick = ctk.CTkFrame(home, fg_color="transparent")
        quick.grid(row=2, column=0, columnspan=4, sticky="w")
        for text, page in [("Register a person", "Register Person"),
                           ("Take attendance", "Live Attendance"), ("View records", "Attendance Records")]:
            button(quick, text, lambda p=page: self.go(p), PURPLE).pack(side="left", padx=7, pady=7)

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
        self.live_log = self.textbox(panel)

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
        label(report, "Daily attendance, last 7 days", 15, "bold").pack(anchor="w", padx=18, pady=(14, 0))
        self.report_chart = self.canvas(report)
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
        chart = tk.Canvas(parent, bg=WHITE, height=220, highlightthickness=0)
        chart.pack(fill="both", expand=True, padx=14, pady=10)
        chart.bind("<Configure>", lambda _: self.draw(chart))
        return chart

    def draw(self, chart):
        chart.delete("all")
        days = [date.today() - timedelta(days=i) for i in range(6, -1, -1)]
        rows = self.db.records()
        counts = [sum(r[2] == d.isoformat() for r in rows) for d in days]
        step, height = chart.winfo_width() / 7, chart.winfo_height()
        for i, (day, count) in enumerate(zip(days, counts)):
            x = step * i + step / 2
            top = height - 28 - (height - 60) * count / max(max(counts), 1)
            chart.create_rectangle(x - step / 5, top, x + step / 5, height - 28,
                                   fill=BLUE if i % 2 else PURPLE, width=0)
            chart.create_text(x, top - 10, text=str(count), fill=INK)
            chart.create_text(x, height - 12, text=day.strftime("%a %d"), fill=MUTED)

    def go(self, name):
        if self.current == "Live Attendance" and name != self.current:
            self.stop()  # never leave the camera running unseen
        self.current = name
        self.pages[name].tkraise()
        self.heading.configure(text=name)
        for key, item in self.nav.items():
            item.configure(fg_color=BLUE if key == name else "transparent")
        self.refresh()

    def tick(self):
        self.clock.configure(text=datetime.now().strftime("%a %d %b %Y, %H:%M:%S"))
        self.status.configure(text="● Camera on" if self.camera else "○ Camera off",
                              text_color="#15975a" if self.camera else MUTED)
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
        for widget, value in zip(self.stats, values):
            widget.configure(text=str(value))
        query = self.people_query.get().lower()
        fill(self.people_table, [p for p in people if query in f"{p[0]} {p[1]}".lower()])
        fill(self.record_table, self.record_rows())
        fill(self.report_table, [(p, n, sum(r[0] == p for r in rows)) for p, n in people])
        self.draw(self.home_chart)
        self.draw(self.report_chart)

    # ---------- actions ----------
    def log(self, text):
        self.activity.insert(0, f"{datetime.now():%H:%M}  {text}")
        for box in (self.home_log, self.live_log):
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("end", "\n\n".join(self.activity[:30]))
            box.configure(state="disabled")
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

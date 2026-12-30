"""Tkinter user interface."""
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from database import COLUMNS, Database, validate
from vision import FaceEngine

SAMPLES = 20     # face images captured per person
STABLE = 8       # consecutive matching frames needed before marking
BG, PANEL, DARK, GREEN = "#eef1f4", "#ffffff", "#2b2b2b", (40, 220, 40)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Face Detection and Attendance System")
        self.geometry("1100x680")
        self.minsize(980, 620)
        self.configure(bg=BG)
        try:
            self.db, self.engine = Database(), FaceEngine()
            self.engine.train(self.db.people())
        except Exception as error:
            messagebox.showerror("Startup failed", str(error))
            raise SystemExit(1)
        self.camera = self.job = self.capture = None
        self.streak = {}
        self.build_ui()
        self.protocol("WM_DELETE_WINDOW", self.close)
        if not self.engine.use_lbph:
            self.log("LBPH unavailable: using the less accurate fallback.")

    def build_ui(self):
        ttk.Style(self).theme_use("clam")
        left = tk.Frame(self, bg=PANEL, width=360, padx=12, pady=10)
        left.pack(side="left", fill="y", padx=(8, 4), pady=8)
        left.pack_propagate(False)
        right = tk.Frame(self, bg=PANEL)
        right.pack(side="right", fill="both", expand=True, padx=(4, 8), pady=8)

        def button(text, command):
            ttk.Button(left, text=text, command=command).pack(fill="x", pady=2)

        def entry(text):
            tk.Label(left, text=text, bg=PANEL, anchor="w").pack(fill="x")
            box = ttk.Entry(left)
            box.pack(fill="x")
            return box

        self.pid_box = entry("Person ID")
        self.name_box = entry("Name")
        self.consent = tk.BooleanVar()
        tk.Checkbutton(left, text="This person gave informed consent", bg=PANEL,
                       variable=self.consent).pack(anchor="w")
        button("Register with webcam", self.register_webcam)
        button("Register from photos", self.register_files)
        button("Delete person (by ID)", self.delete_person)
        ttk.Separator(left).pack(fill="x", pady=6)
        button("Start attendance camera", self.start_attendance)
        button("Stop camera", self.stop)
        button("Recognize from image", self.recognize_file)
        button("Attendance records", self.show_records)
        self.console = tk.Text(left, bg="#fafafa", font=("Courier", 9),
                               state="disabled", wrap="word")
        self.console.pack(fill="both", expand=True, pady=(8, 0))

        self.header = tk.Label(right, text="Camera stopped", bg=DARK, fg="white",
                               anchor="w", padx=8, pady=5)
        self.header.pack(fill="x")
        self.video = tk.Label(right, bg="#d9dde1")
        self.video.pack(fill="both", expand=True)

    def log(self, text):
        self.console.config(state="normal")
        self.console.insert("end", f"[{time.strftime('%H:%M:%S')}] {text}\n")
        self.console.see("end")
        self.console.config(state="disabled")

    # ---------- registration ----------
    def form(self):
        try:
            pid, name = validate(self.pid_box.get(), self.name_box.get())
            if self.db.exists(pid):
                raise ValueError("That ID is already registered.")
            if not self.consent.get():
                raise ValueError("Consent is required before storing face data.")
            return pid, name
        except ValueError as error:
            messagebox.showwarning("Check input", str(error))

    def finish_registration(self, pid, name, faces):
        try:
            self.engine.delete(pid)  # clear any leftover images
            self.engine.save(pid, faces)
            self.db.add_person(pid, name)
            self.engine.train(self.db.people())
        except Exception as error:
            self.engine.delete(pid)
            messagebox.showerror("Registration failed", str(error))
            return
        self.consent.set(False)
        self.log(f"Registered {name} ({pid}), {len(faces)} image(s).")
        messagebox.showinfo("Registered", f"{name} was registered.")

    def register_webcam(self):
        person = self.form()
        if person:
            self.start_camera()
            if self.camera:
                self.capture = {"person": person, "faces": [], "last": 0}

    def register_files(self):
        person = self.form()
        if not person:
            return
        self.stop()
        paths = filedialog.askopenfilenames(
            title="Choose clear photos of ONE person",
            filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp")])
        faces, skipped = [], 0
        for path in paths:
            frame = self.read_image(path)
            found = [] if frame is None else self.engine.detect(frame)
            if len(found) == 1:
                faces.append(found[0][1])
            else:
                skipped += 1
        if faces:
            self.log(f"Skipped {skipped} photo(s).")
            self.finish_registration(*person, faces)
        elif paths:
            messagebox.showwarning("No usable photos",
                                   "Each photo needs exactly one clear, front-facing face.")

    def delete_person(self):
        pid = self.pid_box.get().strip().upper()
        if not self.db.exists(pid):
            messagebox.showwarning("Not found", "Enter a registered ID.")
        elif messagebox.askyesno("Delete", f"Delete face data for {pid}?"):
            self.stop()
            self.engine.delete(pid)
            self.db.delete_person(pid)
            self.engine.train(self.db.people())
            self.log(f"Deleted registration {pid}. Attendance history kept.")

    # ---------- camera and recognition ----------
    def start_camera(self):
        self.stop()
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        camera = cv2.VideoCapture(0, backend)
        if not camera.isOpened():
            camera.release()
            messagebox.showerror(
                "Camera unavailable",
                "Could not open the webcam. Allow camera access in your system "
                "settings, close other camera apps, then try again.")
            return
        self.camera, self.failures, self.streak = camera, 0, {}
        self.loop()

    def start_attendance(self):
        if not self.db.people():
            messagebox.showinfo("No people", "Register someone first.")
            return
        self.start_camera()

    def stop(self):
        if self.job:
            self.after_cancel(self.job)
        if self.camera:
            self.camera.release()
        if self.capture:
            self.log("Registration capture cancelled.")
        self.camera = self.job = self.capture = None
        self.video.config(image="")
        self.video.image = None
        self.header.config(text="Camera stopped")

    def loop(self):
        ok, frame = self.camera.read()
        if not ok:
            self.failures += 1
            if self.failures > 30:
                self.stop()
                messagebox.showerror("Camera error", "No frames. Check permission and connection.")
                return
        else:
            self.failures = 0
            found = self.engine.detect(frame)
            if self.capture:
                if self.capture_step(frame, found):
                    return
            else:
                self.annotate(frame, found, live=True)
            self.show(frame)
        self.job = self.after(30, self.loop)

    def capture_step(self, frame, found):
        data = self.capture
        for (x, y, w, h), face in found:
            cv2.rectangle(frame, (x, y), (x + w, y + h), GREEN, 2)
        if len(found) == 1 and time.time() - data["last"] > 0.4:
            data["faces"].append(found[0][1])
            data["last"] = time.time()
        self.header.config(text=f"Capturing {len(data['faces'])}/{SAMPLES}: "
                                "one face only, turn your head slightly")
        if len(data["faces"]) < SAMPLES:
            return False
        self.capture = None
        self.stop()
        self.finish_registration(*data["person"], data["faces"])
        return True

    def annotate(self, frame, found, live):
        """Draw boxes; in live mode also mark attendance. Return matches."""
        people, matches, seen = self.db.people(), [], {}
        title = "No face detected"
        for (x, y, w, h), face in found:
            label, score = self.engine.recognize(face)
            text = "Unknown"
            if label in people:
                pid, name = people[label]
                matches.append((pid, name))
                text = f"Name: {name} | Score: {score}"
                if live:
                    seen[label] = self.streak.get(label, 0) + 1
                    if seen[label] == STABLE:
                        new = self.db.mark(pid, name)
                        self.log(f"{name} ({pid}): " +
                                 ("attendance marked." if new else "already marked today."))
            title = text
            cv2.rectangle(frame, (x, y), (x + w, y + h), GREEN, 2)
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
            top = max(y - th - 12, 0)
            cv2.rectangle(frame, (x, top), (x + tw + 8, top + th + 10), (43, 43, 43), -1)
            cv2.putText(frame, text, (x + 4, top + th + 4),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        self.streak = seen
        self.header.config(text=title)
        return matches

    def read_image(self, path):
        try:
            return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        except (OSError, cv2.error):
            return None

    def show(self, frame):
        image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        image.thumbnail((max(self.video.winfo_width() - 4, 320),
                         max(self.video.winfo_height() - 4, 240)))
        photo = ImageTk.PhotoImage(image)
        self.video.config(image=photo)
        self.video.image = photo  # keep a reference

    def recognize_file(self):
        self.stop()
        path = filedialog.askopenfilename(filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp")])
        if not path:
            return
        frame = self.read_image(path)
        if frame is None:
            messagebox.showerror("Bad image", "That file could not be read as an image.")
            return
        matches = self.annotate(frame, self.engine.detect(frame), live=False)
        self.show(frame)
        self.update_idletasks()
        for pid, name in dict(matches).items():
            if messagebox.askyesno("Human review", f"Mark {name} ({pid}) present today?"):
                new = self.db.mark(pid, name)
                self.log(f"{name} ({pid}): " + ("attendance marked." if new else "already marked today."))
        if not matches:
            self.log("No registered face recognized in the image.")

    # ---------- records ----------
    def show_records(self):
        window = tk.Toplevel(self)
        window.title("Attendance records")
        window.geometry("650x400")
        query = tk.StringVar()
        tk.Label(window, text="Search ID, name or date (YYYY-MM-DD)").pack(anchor="w", padx=8)
        ttk.Entry(window, textvariable=query).pack(fill="x", padx=8)
        table = ttk.Treeview(window, columns=COLUMNS, show="headings")
        for column in COLUMNS:
            table.heading(column, text=column)
            table.column(column, width=130)
        table.pack(fill="both", expand=True, padx=8, pady=8)

        def refresh(*_):
            table.delete(*table.get_children())
            for row in self.db.records(query.get()):
                table.insert("", "end", values=row)

        def export():
            path = filedialog.asksaveasfilename(
                parent=window, defaultextension=".csv", filetypes=[("CSV", "*.csv")])
            if not path:
                return
            try:
                self.db.export_csv(path, self.db.records(query.get()))
                messagebox.showinfo("Exported", path, parent=window)
            except OSError as error:
                messagebox.showerror("Export failed", str(error), parent=window)

        query.trace_add("write", refresh)
        ttk.Button(window, text="Refresh", command=refresh).pack(side="left", padx=8, pady=6)
        ttk.Button(window, text="Export shown rows to CSV", command=export).pack(side="right", padx=8, pady=6)
        refresh()

    def close(self):
        self.stop()
        self.db.con.close()
        self.destroy()

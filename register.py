"""Register Person page: live laptop-camera preview and manual photo capture."""
import sys
import time
import tkinter as tk
from tkinter import messagebox

import cv2
import customtkinter as ctk
from PIL import Image, ImageTk

from database import FACES, validate
from live import GREEN, RED, LiveApp
from ui import BLUE, MUTED, PURPLE, button, card, label

MINIMUM, MAXIMUM = 5, 30
ANGLES = ["look straight", "turn slightly left", "turn slightly right",
          "tilt your chin up a little", "tilt your chin down a little"]


def open_laptop_camera():
    """Open the built-in camera (index 0) with OpenCV and check that it sends frames."""
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    capture = cv2.VideoCapture(0, backend)
    if capture.isOpened():
        for _ in range(20):  # allow the camera to warm up
            if capture.read()[0]:
                return capture
            cv2.waitKey(30)
    capture.release()
    raise RuntimeError("Could not open the laptop camera. Allow camera access in Windows "
                       "settings and close other apps that use it.")


class RegisterApp(LiveApp):
    reg_camera = reg_job = person = None

    def set_camera(self, state):
        """Update the top bar if this version of live.py supports it."""
        update = getattr(super(), "set_camera", None)
        if update:
            update(state)

    def build_pages(self):
        super().build_pages()
        page = self.pages["Register Person"]
        for child in page.winfo_children():
            child.destroy()
        form = card(page)
        form.pack(side="left", fill="y", padx=6, pady=6)
        label(form, "New registration", 18, "bold").pack(anchor="w", padx=20, pady=12)
        self.pid_box = ctk.CTkEntry(form, placeholder_text="Person ID, e.g. S101", width=300, height=38)
        self.name_box = ctk.CTkEntry(form, placeholder_text="Student name", width=300, height=38)
        self.pid_box.pack(padx=20, pady=4)
        self.name_box.pack(padx=20, pady=4)
        self.consent = tk.BooleanVar()
        ctk.CTkCheckBox(form, text="The student gave informed consent",
                        variable=self.consent).pack(anchor="w", padx=20, pady=10)
        self.open_btn = button(form, "Open Laptop Camera", self.open_registration)
        self.capture_btn = button(form, "Capture Photo", self.capture_photo, PURPLE)
        self.save_btn = button(form, "Save Registration", self.save_registration, GREEN)
        self.close_btn = button(form, "Close Camera (discard photos)", self.stop, MUTED)
        for item in (self.open_btn, self.capture_btn, self.save_btn, self.close_btn):
            item.pack(fill="x", padx=20, pady=4)
        self.count_label = label(form, "", 14, "bold")
        self.count_label.pack(anchor="w", padx=20, pady=(10, 0))
        self.reg_status = label(form, "", 13, "bold", BLUE)
        self.reg_status.configure(wraplength=300, justify="left")
        self.reg_status.pack(anchor="w", padx=20, pady=8)

        view = card(page)
        view.pack(side="left", fill="both", expand=True, padx=6, pady=6)
        stage = tk.Frame(view, bg="#dfe3ee")
        stage.pack(fill="both", expand=True, padx=10, pady=10)
        stage.pack_propagate(False)
        self.reg_video = tk.Label(stage, bg="#dfe3ee", compound="center")
        self.reg_video.pack(fill="both", expand=True)
        self.reset_registration()

    def say(self, text, color=BLUE, hold=0):
        self.reg_status.configure(text=text, text_color=color)
        self.hold_until = time.time() + hold

    def reset_registration(self):
        self.faces, self.person, self.found, self.frames_failed = [], None, [], 0
        self.reg_video.config(image="", text="Camera is closed.")
        self.reg_video.image = None
        for box in (self.pid_box, self.name_box):
            box.configure(state="normal")
        self.open_btn.configure(state="normal")
        for item in (self.capture_btn, self.save_btn, self.close_btn):
            item.configure(state="disabled")
        self.show_count()
        self.say("", BLUE)

    def show_count(self):
        hint = f"\nNext: {ANGLES[len(self.faces) % 5]}" if self.person else ""
        self.count_label.configure(text=f"Photos captured: {len(self.faces)} (at least {MINIMUM}){hint}")
        ready = self.reg_camera and len(self.faces) >= MINIMUM
        self.save_btn.configure(state="normal" if ready else "disabled")

    def open_registration(self):
        try:
            pid, name = validate(self.pid_box.get(), self.name_box.get())
            if self.db.exists(pid):
                raise ValueError("That ID is already registered.")
            if any((FACES / pid).glob("*.png")):
                raise ValueError(f"Images already exist in data/faces/{pid}. Use another ID.")
            if not self.consent.get():
                raise ValueError("Informed consent is required before capturing images.")
        except ValueError as error:
            self.say(f"Registration failed: {error}", RED)
            return
        self.stop()  # releases any other camera use first
        self.say("Camera starting…")
        self.set_camera("Camera Starting")
        self.update_idletasks()
        try:
            self.reg_camera = open_laptop_camera()
        except RuntimeError as error:
            self.set_camera("Camera Error")
            self.say(f"Registration failed: {error}", RED)
            return
        self.person = (pid, name)
        for box, value in ((self.pid_box, pid), (self.name_box, name)):
            box.delete(0, "end")
            box.insert(0, value)
            box.configure(state="disabled")  # photos stay tied to this student
        self.open_btn.configure(state="disabled")
        self.close_btn.configure(state="normal")
        self.set_camera("Camera Connected")
        self.say("Camera connected.", GREEN, hold=1.5)
        self.show_count()
        self.preview()

    def preview(self):
        ok, frame = self.reg_camera.read()
        if not ok:
            self.frames_failed += 1
            if self.frames_failed > 30:
                self.stop()
                self.say("Registration failed: camera disconnected.", RED)
                return
        else:
            self.frames_failed = 0
            self.found = self.engine.detect(frame)
            for (x, y, w, h), _ in self.found:
                cv2.rectangle(frame, (x, y), (x + w, y + h), (40, 220, 40), 2)
            picture = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            picture.thumbnail((max(self.reg_video.winfo_width() - 4, 320),
                               max(self.reg_video.winfo_height() - 4, 240)))
            self.reg_video.image = ImageTk.PhotoImage(picture)
            self.reg_video.config(image=self.reg_video.image, text="")
            one = len(self.found) == 1
            self.capture_btn.configure(state="normal" if one and len(self.faces) < MAXIMUM else "disabled")
            if time.time() >= self.hold_until:
                text = "Face detected." if one else "Show only one face." if self.found else "No face detected."
                self.say(f"Camera connected. {text}", GREEN if one else MUTED)
        self.reg_job = self.after(30, self.preview)

    def capture_photo(self):
        if not self.consent.get():
            self.say("Registration failed: consent was withdrawn.", RED, hold=3)
        elif self.reg_camera and len(self.found) == 1 and len(self.faces) < MAXIMUM:
            self.faces.append(self.found[0][1])
            self.say("Photo captured.", GREEN, hold=1)
            self.show_count()

    def save_registration(self):
        if not self.person or len(self.faces) < MINIMUM or not self.consent.get():
            self.say(f"Registration failed: consent and {MINIMUM} photos are required.", RED, hold=3)
            return
        (pid, name), faces = self.person, self.faces
        matches = [label_id for label_id, _ in map(self.engine.recognize, faces) if label_id is not None]
        if matches:
            other = self.db.people().get(max(set(matches), key=matches.count))
            if other and not messagebox.askyesno(
                    "Possible duplicate", f"This face looks like {other[1]} (ID {other[0]}). Register anyway?"):
                return
        created = False
        try:
            if self.db.exists(pid) or any((FACES / pid).glob("*.png")):
                raise ValueError("That ID is already in use.")
            created = True
            self.engine.save(pid, faces)
            self.db.add_person(pid, name)
            self.engine.train(self.db.people())
        except Exception as error:
            if created and not self.db.exists(pid):
                self.engine.delete(pid)  # removes only the images written just now
            self.say(f"Registration failed: {error}", RED, hold=5)
            return
        self.stop()
        self.pid_box.delete(0, "end")
        self.name_box.delete(0, "end")
        self.consent.set(False)
        self.log(f"Registered {name} ({pid}), {len(faces)} image(s).")
        self.say(f"Registration successful: {name} ({pid}), {len(faces)} photos.", GREEN)

    def close_registration(self):
        if self.reg_job:
            self.after_cancel(self.reg_job)
            self.reg_job = None
        if self.reg_camera:
            self.reg_camera.release()
            self.reg_camera = None
            self.reset_registration()

    def stop(self):
        was_open = self.reg_camera
        self.close_registration()
        super().stop()
        if was_open:
            self.set_camera("Camera Disconnected")

    def go(self, name):
        if self.current == "Register Person" and name != self.current:
            self.stop()
        super().go(name)

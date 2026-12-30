"""Start the Face Detection and Attendance System."""
import customtkinter as ctk

from register import RegisterApp


def add_footer(app):
    """A centred credit line under every page."""
    body = app.pages["Dashboard"].master
    footer = ctk.CTkFrame(app, fg_color="#f3f5fa", corner_radius=0)
    footer.pack(side="bottom", fill="x", before=body)
    line = ctk.CTkFrame(footer, fg_color="transparent")
    line.pack(pady=(0, 4))
    for text, color in (("Made with", "#6b7390"), ("♥", "#e6396f"), ("by Ishika Goyal", "#6b7390")):
        ctk.CTkLabel(line, text=text, text_color=color, height=18,
                     font=ctk.CTkFont("Segoe UI", 12)).pack(side="left", padx=2)


if __name__ == "__main__":
    app = RegisterApp()
    add_footer(app)
    app.mainloop()
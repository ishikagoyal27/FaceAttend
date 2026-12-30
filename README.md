# FaceAttend
FaceAttend is an AI-powered face recognition attendance management system built with Python, OpenCV and MediaPipe. It features automated attendance tracking, real-time face detection, liveness verification, student registration and attendance analytics.
# Face Detection and Attendance System

## Design and technology
- **Tkinter:** a desktop window with direct webcam display and no server.
- **From your image:** light two-panel layout, green face box, dark label strips. The code editor on the left of the image became controls and an activity log.
- **OpenCV Haar + LBPH:** runs offline. If `cv2.face` is missing, it falls back to template matching (less accurate).
- **SQLite:** one attendance row per ID per day.
- "Score" replaces the image's "Confidence %", because it is not a true probability.

## Files
    face_attendance/
      main.py  app.py  database.py  vision.py  requirements.txt  README.md
      data/            (created on first run)
        attendance.db
        faces/<ID>/*.png

## Install (Python 3.9+; internet needed only for this step)
Windows (PowerShell):

    py -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python main.py

macOS / Linux:

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python main.py

Linux, if Tkinter is missing (Debian/Ubuntu): `sudo apt install python3-tk python3-venv`

## Use and test
1. Enter an ID (e.g. S101) and name, tick consent, click **Register with webcam**. About 20 images are captured. Or use **Register from photos** (10+ varied photos work best).
2. Click **Start attendance camera**. After 8 matching frames, attendance is marked.
3. Keep looking or restart the camera: no second row is added that day.
4. **Recognize from image** asks you to confirm before marking.
5. **Attendance records**: search, then export the shown rows.
6. Test an unregistered, consenting person: they should show "Unknown".

Sample CSV:

    Person ID,Name,Date,Time
    S101,Asha Verma,2026-12-29,09:05:12

## Troubleshooting
- **Camera fails:** Windows: Settings > Privacy & security > Camera. macOS: System Settings > Privacy & Security > Camera (allow Terminal or your IDE). Linux: check `/dev/video0` and the `video` group. Change `VideoCapture(0, ...)` to `1` for an external camera.
- **`cv2.face` missing:** in the venv, uninstall `opencv-python`, `opencv-python-headless` and `opencv-contrib-python`, then reinstall the requirements.
- **Unknown or wrong person:** improve lighting and re-register. Tune `LBPH_LIMIT` in `vision.py` (lower is stricter).

## Limitations
- Recognition is not perfectly accurate. Look-alikes, glasses, masks, side angles and backlight cause errors. Use even, front lighting.
- There is **no liveness detection**: a printed photo or phone screen can fool it.
- Names drawn on the video support English letters only.
- A person must review records. Do not use this alone for grades, pay or discipline.

## Privacy and consent
- Get informed consent first, and offer a non-biometric way to sign in.
- Everything stays in `data/` on this computer. Nothing is uploaded by the app.
- Files are **not encrypted**. Limit access, and keep the folder and CSV exports out of shared or cloud-synced locations.
- **Delete person** removes face images and registration, but keeps attendance history. To erase everything, close the app and delete `data/` and any exports.

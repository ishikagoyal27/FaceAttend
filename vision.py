"""Face detection (Haar cascade) and recognition (LBPH, with a fallback)."""
import shutil

import cv2
import numpy as np

from database import FACES

SIZE = (150, 150)
LBPH_LIMIT = 65       # lower distance = closer match; lower this to be stricter
FALLBACK_LIMIT = 0.65  # higher correlation = closer match; raise to be stricter


class FaceEngine:
    def __init__(self):
        self.detector = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if self.detector.empty():
            raise RuntimeError("Face detector file missing. Reinstall OpenCV.")
        self.use_lbph = hasattr(cv2, "face")
        self.model, self.samples = None, []

    def detect(self, frame):
        """Return [((x, y, w, h), prepared_face), ...]."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        boxes = self.detector.detectMultiScale(gray, 1.2, 5, minSize=(80, 80))
        return [((x, y, w, h),
                 cv2.equalizeHist(cv2.resize(gray[y:y + h, x:x + w], SIZE)))
                for x, y, w, h in boxes]

    def save(self, pid, faces):
        folder = FACES / pid
        folder.mkdir(parents=True, exist_ok=True)
        for i, face in enumerate(faces):
            ok, buf = cv2.imencode(".png", face)
            if not ok:
                raise OSError("Could not encode a face image.")
            buf.tofile(str(folder / f"{i:03}.png"))  # safe for non-English paths

    def delete(self, pid):
        shutil.rmtree(FACES / pid, ignore_errors=True)

    def train(self, people):
        images, labels = [], []
        for label, (pid, _) in people.items():
            for path in (FACES / pid).glob("*.png"):
                img = cv2.imdecode(np.fromfile(str(path), np.uint8), 0)
                if img is not None:
                    images.append(img)
                    labels.append(label)
        self.samples = list(zip(labels, images))
        self.model = None
        if images and self.use_lbph:
            self.model = cv2.face.LBPHFaceRecognizer_create()
            self.model.train(images, np.array(labels))

    def recognize(self, face):
        """Return (label or None, score 0-100). The score is NOT a probability."""
        if not self.samples:
            return None, 0
        if self.model is not None:
            label, dist = self.model.predict(face)
            return (label if dist <= LBPH_LIMIT else None), max(0, int(100 - dist))
        score, label = max(
            (float(cv2.matchTemplate(face, img, cv2.TM_CCOEFF_NORMED)[0][0]), lab)
            for lab, img in self.samples)
        return (label if score >= FALLBACK_LIMIT else None), max(0, int(score * 100))

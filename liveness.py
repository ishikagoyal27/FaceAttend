"""Random blink / head-turn challenge using MediaPipe Face Landmarker."""
import math
import random
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).resolve().parent / "models" / "face_landmarker.task"
EYES = ([33, 160, 158, 133, 153, 144], [362, 385, 387, 263, 373, 380])
TEXT = {"blink": "Blink your eyes", "left": "Turn your head to YOUR left",
        "right": "Turn your head to YOUR right"}


class Landmarks:
    def __init__(self):
        if not MODEL.exists():
            raise RuntimeError(f"Liveness model missing: {MODEL}")
        import mediapipe as mp
        self.mp = mp
        options = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=MODEL.read_bytes()), num_faces=1)
        self.model = mp.tasks.vision.FaceLandmarker.create_from_options(options)

    def measure(self, frame):
        """Return (eye aspect ratio, yaw ratio) or None. Yaw 0.5 means facing forward."""
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB,
                              data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        result = self.model.detect(image)
        if not result.face_landmarks:
            return None
        h, w = frame.shape[:2]
        p = np.array([(m.x * w, m.y * h) for m in result.face_landmarks[0]])
        ear = sum((math.dist(p[b], p[f]) + math.dist(p[c], p[e])) / (2 * math.dist(p[a], p[d]))
                  for a, b, c, d, e, f in EYES) / 2
        # nose tip position between the two face edges
        yaw = (p[1][0] - p[234][0]) / (p[454][0] - p[234][0])
        return ear, float(yaw)


class Challenge:
    """update() returns True once the action is done, starting from a neutral face."""

    def __init__(self, now, kind=None, seconds=8):
        self.kind = kind or random.choice(list(TEXT))
        self.deadline = now + seconds
        self.stage = self.count = 0

    def update(self, ear, yaw):
        neutral = 0.4 < yaw < 0.6
        if self.kind == "blink":  # open -> closed -> open, while facing forward
            steps = (neutral and ear > 0.23, neutral and ear < 0.18, neutral and ear > 0.23)
        else:  # the camera image is not mirrored: your left moves the nose to image right
            turned = yaw > 0.68 if self.kind == "left" else yaw < 0.32
            steps = (neutral, turned)
        self.count = self.count + 1 if steps[self.stage] else 0
        if self.count >= (1 if self.kind == "blink" else 2):
            self.stage, self.count = self.stage + 1, 0
        return self.stage == len(steps)

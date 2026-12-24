"""Step 1: photo quality check (blur, brightness, image size)."""
from dataclasses import dataclass, field
from typing import List

import cv2
import numpy as np

from config import settings


@dataclass
class QualityResult:
    width: int
    height: int
    blur_score: float
    brightness: float
    ok: bool
    notes: List[str] = field(default_factory=list)


def unreadable() -> QualityResult:
    return QualityResult(0, 0, 0.0, 0.0, False, ["file could not be read as an image"])


def assess(image: np.ndarray) -> QualityResult:
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Normalise size so the blur score does not depend on resolution
    scale = 800.0 / max(h, w)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    blur = float(cv2.Laplacian(small, cv2.CV_64F).var())
    brightness = float(gray.mean())

    notes: List[str] = []
    if min(h, w) < settings.MIN_IMAGE_SIDE:
        notes.append(f"image too small ({w}x{h}); need at least {settings.MIN_IMAGE_SIDE}px on the short side")
    if blur < settings.MIN_BLUR_SCORE:
        notes.append("photo is blurry; hold the camera steady and retake")
    if brightness < settings.MIN_BRIGHTNESS:
        notes.append("photo is too dark")
    elif brightness > settings.MAX_BRIGHTNESS:
        notes.append("photo is overexposed")

    return QualityResult(w, h, round(blur, 2), round(brightness, 2), not notes, notes)

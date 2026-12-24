"""Draws damage masks and labels on a photo for the report / review screen."""
from typing import List

import cv2
import numpy as np

from agent.matching import Match


def draw(image: np.ndarray, matches: List[Match]) -> np.ndarray:
    out = image.copy()
    overlay = image.copy()
    for m in matches:
        overlay[m.damage.mask] = (0, 0, 230)
    out = cv2.addWeighted(overlay, 0.35, out, 0.65, 0)
    scale = max(out.shape[:2]) / 1000.0
    for m in matches:
        contours, _ = cv2.findContours(m.damage.mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(out, contours, -1, (0, 0, 255), max(2, int(2 * scale)))
        x1, y1 = int(m.damage.bbox[0]), int(m.damage.bbox[1])
        text = f"{m.part.replace('_', ' ')} | {m.damage.label} | {m.severity}"
        font_scale = max(0.5, 0.6 * scale)
        thick = max(1, int(scale))
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thick)
        y0 = max(th + 6, y1)
        cv2.rectangle(out, (x1, y0 - th - 6), (x1 + tw + 6, y0 + 2), (0, 0, 180), -1)
        cv2.putText(out, text, (x1 + 3, y0 - 3), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), thick,
                    cv2.LINE_AA)
    return out

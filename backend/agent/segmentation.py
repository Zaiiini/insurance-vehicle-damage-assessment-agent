"""Steps 2 and 3: damage segmentation and car part segmentation."""
from dataclasses import dataclass
from typing import List

import cv2
import numpy as np

from config import settings
from models import loader


@dataclass
class Segment:
    label: str
    confidence: float
    bbox: List[float]          # x1, y1, x2, y2
    mask: np.ndarray           # bool array, same H x W as the source image

    @property
    def area(self) -> int:
        return int(self.mask.sum())


def _to_segments(result, image: np.ndarray) -> List[Segment]:
    if result.masks is None or result.boxes is None:
        return []
    h, w = image.shape[:2]
    segments: List[Segment] = []
    for i, poly in enumerate(result.masks.xy):
        if poly is None or len(poly) < 3:
            continue
        m = np.zeros((h, w), dtype=np.uint8)
        cv2.fillPoly(m, [np.round(poly).astype(np.int32)], 1)
        if m.sum() == 0:
            continue
        cls = int(result.boxes.cls[i])
        segments.append(
            Segment(
                label=str(result.names[cls]),
                confidence=float(result.boxes.conf[i]),
                bbox=[float(v) for v in result.boxes.xyxy[i].tolist()],
                mask=m.astype(bool),
            )
        )
    return segments


def _run_batch(model, images: List[np.ndarray], conf: float) -> List[List[Segment]]:
    """One forward pass per BATCH_SIZE photos instead of one per photo."""
    out: List[List[Segment]] = []
    size = max(1, settings.BATCH_SIZE)
    for start in range(0, len(images), size):
        chunk = images[start:start + size]
        results = model.predict(chunk, conf=conf, imgsz=settings.IMGSZ, verbose=False)
        out += [_to_segments(r, img) for r, img in zip(results, chunk)]
    return out


def _rect(h: int, w: int, x1: float, y1: float, x2: float, y2: float) -> np.ndarray:
    m = np.zeros((h, w), dtype=bool)
    m[int(y1 * h):int(y2 * h), int(x1 * w):int(x2 * w)] = True
    return m


def _mock_segment(label: str, conf: float, mask: np.ndarray) -> Segment:
    ys, xs = np.where(mask)
    return Segment(label, conf, [float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())], mask)


def _mock_damage(image: np.ndarray) -> List[Segment]:
    h, w = image.shape[:2]
    return [_mock_segment("dent", 0.82, _rect(h, w, 0.20, 0.60, 0.40, 0.80))]


def _mock_parts(image: np.ndarray) -> List[Segment]:
    h, w = image.shape[:2]
    return [_mock_segment("front_bumper", 0.90, _rect(h, w, 0.10, 0.50, 0.60, 0.90))]


def detect_damage_batch(images: List[np.ndarray]) -> List[List[Segment]]:
    if settings.MOCK_MODELS:
        return [_mock_damage(img) for img in images]
    return _run_batch(loader.get_damage_model(), images, settings.DAMAGE_CONF)


def detect_parts_batch(images: List[np.ndarray]) -> List[List[Segment]]:
    if settings.MOCK_MODELS:
        return [_mock_parts(img) for img in images]
    return _run_batch(loader.get_parts_model(), images, settings.PARTS_CONF)


def detect_damage(image: np.ndarray) -> List[Segment]:
    return detect_damage_batch([image])[0]


def detect_parts(image: np.ndarray) -> List[Segment]:
    return detect_parts_batch([image])[0]

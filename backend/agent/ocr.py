"""Step 4: licence plate (fast-alpr) and VIN (PaddleOCR) reading. Both are optional and fail soft."""
import logging
import re
import threading
from typing import Any, List, Optional, Tuple

import numpy as np

from config import settings

log = logging.getLogger("agent.ocr")
_lock = threading.Lock()
_alpr: Any = None
_paddle: Any = None
_disabled = set()

VIN_RE = re.compile(r"[A-HJ-NPR-Z0-9]{17}")  # VINs never contain I, O or Q


def _get_alpr():
    global _alpr
    with _lock:
        if _alpr is None:
            from fast_alpr import ALPR

            _alpr = ALPR()
        return _alpr


def _get_paddle():
    global _paddle
    with _lock:
        if _paddle is None:
            from paddleocr import PaddleOCR

            _paddle = PaddleOCR(lang="en")
        return _paddle


def read_plate(image: np.ndarray) -> Optional[Tuple[str, float]]:
    if settings.MOCK_MODELS or not settings.ENABLE_OCR or "plate" in _disabled:
        return None
    try:
        best: Optional[Tuple[str, float]] = None
        for r in _get_alpr().predict(image):
            if r.ocr is None or not r.ocr.text:
                continue
            conf = r.ocr.confidence
            conf = float(np.mean(conf)) if isinstance(conf, (list, tuple)) else float(conf)
            text = re.sub(r"[^A-Z0-9]", "", r.ocr.text.upper())
            if text and (best is None or conf > best[1]):
                best = (text, conf)
        return best
    except ImportError:
        log.warning("fast-alpr not installed; plate reading disabled")
        _disabled.add("plate")
    except Exception:
        log.exception("plate reading failed")
    return None


def _paddle_texts(image: np.ndarray) -> List[Tuple[str, float]]:
    """Return [(text, confidence)] handling both PaddleOCR 2.x and 3.x output formats."""
    out = _get_paddle().ocr(image)
    texts: List[Tuple[str, float]] = []
    for page in out or []:
        if page is None:
            continue
        if hasattr(page, "get") and page.get("rec_texts") is not None:      # 3.x
            texts += [(str(t), float(s)) for t, s in zip(page["rec_texts"], page["rec_scores"])]
        elif isinstance(page, list):                                          # 2.x
            for line in page:
                try:
                    texts.append((str(line[1][0]), float(line[1][1])))
                except (IndexError, TypeError, ValueError):
                    continue
    return texts


def read_vin(image: np.ndarray) -> Optional[Tuple[str, float]]:
    if settings.MOCK_MODELS or not settings.ENABLE_OCR or "vin" in _disabled:
        return None
    try:
        texts = _paddle_texts(image)
        best: Optional[Tuple[str, float]] = None
        for text, conf in texts:
            cleaned = re.sub(r"[^A-Z0-9]", "", text.upper())
            m = VIN_RE.search(cleaned)
            if m and (best is None or conf > best[1]):
                best = (m.group(0), conf)
        return best
    except ImportError:
        log.warning("paddleocr not installed; VIN reading disabled")
        _disabled.add("vin")
    except Exception:
        log.exception("VIN reading failed")
    return None

"""Downloads and lazily loads the two YOLO segmentation models (once per process)."""
import logging
import threading
import urllib.request
from pathlib import Path
from typing import Any, Optional

from config import settings

log = logging.getLogger("models")
_lock = threading.Lock()
_cache: dict = {}


def ensure_weights(path: Path, url: str) -> Path:
    """Download weights if they are not on disk yet."""
    if path.exists() and path.stat().st_size > 0:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    log.info("Downloading %s -> %s", url, path)
    req = urllib.request.Request(url, headers={"User-Agent": "claims-agent/1.0"})
    with urllib.request.urlopen(req, timeout=300) as resp, open(tmp, "wb") as out:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    tmp.replace(path)
    return path


def _load(key: str, path: Path, url: str) -> Any:
    with _lock:
        if key not in _cache:
            from ultralytics import YOLO  # heavy import, keep it lazy

            ensure_weights(path, url)
            log.info("Loading model '%s'", key)
            _cache[key] = YOLO(str(path))
        return _cache[key]


def get_damage_model() -> Optional[Any]:
    """Damage segmentation (YOLO26s-seg). Returns None in mock mode."""
    if settings.MOCK_MODELS:
        return None
    return _load("damage", settings.DAMAGE_MODEL_PATH, settings.DAMAGE_MODEL_URL)


def get_parts_model() -> Optional[Any]:
    """Car parts segmentation (YOLOv11m-seg). Returns None in mock mode."""
    if settings.MOCK_MODELS:
        return None
    return _load("parts", settings.PARTS_MODEL_PATH, settings.PARTS_MODEL_URL)


def preload() -> None:
    get_damage_model()
    get_parts_model()

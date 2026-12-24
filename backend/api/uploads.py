"""Validates and stores uploaded photos."""
import re
import uuid
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np
from fastapi import HTTPException, UploadFile

from config import settings
from db.models import Photo

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email(email):
    if email and not EMAIL_RE.match(email.strip()):
        raise HTTPException(status_code=422, detail="Invalid email address")
    return email.strip() if email else None


async def save_photos(claim_id: str, files: List[UploadFile], already_stored: int = 0) -> List[Photo]:
    """Returns Photo rows (not yet added to a session). Files are written to disk."""
    files = [f for f in files if f is not None and f.filename]
    if not files:
        raise HTTPException(status_code=422, detail="At least one photo is required")
    if already_stored + len(files) > settings.MAX_PHOTOS_PER_CLAIM:
        raise HTTPException(status_code=413,
                            detail=f"A claim can have at most {settings.MAX_PHOTOS_PER_CLAIM} photos")

    claim_dir = settings.UPLOAD_DIR / claim_id
    claim_dir.mkdir(parents=True, exist_ok=True)
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    saved: List[Tuple[Path, Photo]] = []
    try:
        for f in files:
            ext = Path(f.filename).suffix.lower()
            if ext not in settings.ALLOWED_EXTENSIONS:
                raise HTTPException(status_code=415, detail=f"{f.filename}: unsupported file type")
            data = await f.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise HTTPException(status_code=413,
                                    detail=f"{f.filename}: larger than {settings.MAX_UPLOAD_MB} MB")
            if cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) is None:
                raise HTTPException(status_code=422, detail=f"{f.filename}: not a valid image")
            photo_id = uuid.uuid4().hex
            target = claim_dir / f"{photo_id}{ext}"
            target.write_bytes(data)
            photo = Photo(id=photo_id, claim_id=claim_id, original_name=Path(f.filename).name[:255],
                          path=str(target.relative_to(settings.DATA_DIR)))
            saved.append((target, photo))
    except Exception:
        for target, _ in saved:     # do not leave orphan files if any file was rejected
            target.unlink(missing_ok=True)
        raise
    return [p for _, p in saved]

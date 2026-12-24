"""The agent: runs the whole pipeline for one claim (called by the job worker, see jobs.py).

upload -> quality check -> damage seg -> part seg -> plate/VIN -> matching -> confidence -> draft report
Any step that lacks evidence ends in status `needs_photos` with a message saying what is missing.
"""
import logging
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

import cv2
import numpy as np
from sqlalchemy.orm import Session

from agent import annotate, confidence, matching, ocr, quality, report, segmentation
from agent.segmentation import Segment
from config import settings
from db.models import (CLOSED_STATUSES, REPORT_ACCEPTED, REPORT_PENDING, STATUS_FAILED, STATUS_NEEDS_PHOTOS,
                       STATUS_PROCESSING, STATUS_READY, Claim, ClaimantReport, Finding, Photo)
from db.session import SessionLocal

log = logging.getLogger("agent.pipeline")

Reading = Optional[Tuple[str, float]]


@dataclass
class PhotoWork:
    photo: Photo
    image: np.ndarray
    damages: List[Segment]
    parts: List[Segment]
    matches: List[matching.Match]

    def coverage(self, keyword: Optional[str] = None) -> float:
        """Share of the frame covered by detected car parts (optionally only parts whose label has `keyword`)."""
        masks = [p.mask for p in self.parts if keyword is None or keyword in p.label.lower()]
        if not masks:
            return 0.0
        return float(np.logical_or.reduce(masks).mean())

    def part_conf(self, keyword: str) -> float:
        return max((p.confidence for p in self.parts if keyword in p.label.lower()), default=0.0)


def _ask_for_photos(db: Session, claim: Claim, reasons: List[str]) -> None:
    claim.status = STATUS_NEEDS_PHOTOS
    claim.missing_items = reasons
    claim.message = "We need more photos before we can finish your report: " + " ".join(reasons)
    db.commit()


def _scan(work: List[PhotoWork], reader: Callable[[np.ndarray], Reading], stop_at: float) -> Reading:
    """Run an OCR reader over photos in the given order; stop as soon as a read is confident enough."""
    best: Reading = None
    for w in work:
        r = reader(w.image)
        if r is not None and (best is None or r[1] > best[1]):
            best = r
        if best is not None and best[1] >= stop_at:
            break
    return best


def _plate_order(work: List[PhotoWork]) -> List[PhotoWork]:
    # Photos where the parts model saw a licence plate first; the rest after, as a fallback
    return sorted(work, key=lambda w: w.part_conf("license-plate"), reverse=True)


def _vin_candidates(work: List[PhotoWork]) -> List[PhotoWork]:
    """A VIN is only legible in close-ups (VIN plate, door-jamb sticker, dashboard through the windshield).
    Skip photos that are clearly damage shots of body panels; try the most VIN-like photos first."""
    if settings.VIN_SCAN_ALL_PHOTOS:
        return list(work)
    keep = [w for w in work if not (w.damages and w.coverage() > settings.VIN_MAX_PANEL_COVERAGE)]
    return sorted(keep, key=lambda w: (bool(w.damages), -w.coverage("windshield"), w.coverage()))


def _run(db: Session, claim_id: str) -> None:
    claim = db.get(Claim, claim_id)
    if claim is None or claim.status in CLOSED_STATUSES:
        return

    # ---- reset ----
    claim.status = STATUS_PROCESSING
    claim.message = None
    claim.missing_items = []
    claim.report_path = None
    claim.report_stale = False
    db.query(Finding).filter(Finding.claim_id == claim_id).delete(synchronize_session=False)
    # findings created from accepted policyholder reports are gone too: put those reports back in the review queue
    db.query(ClaimantReport).filter(ClaimantReport.claim_id == claim_id, ClaimantReport.status == REPORT_ACCEPTED) \
        .update({"status": REPORT_PENDING, "finding_id": None, "reviewed_by_id": None, "reviewed_at": None},
                synchronize_session=False)
    db.commit()
    db.refresh(claim)
    photos = list(claim.photos)

    # ---- 1. quality check ----
    good: List[Tuple[Photo, np.ndarray]] = []
    issues: List[str] = []
    for p in photos:
        img = cv2.imread(str(settings.DATA_DIR / p.path))
        q = quality.unreadable() if img is None else quality.assess(img)
        p.width, p.height = q.width, q.height
        p.blur_score, p.brightness = q.blur_score, q.brightness
        p.quality_ok, p.quality_notes = q.ok, q.notes
        p.annotated_path = None
        if q.ok:
            good.append((p, img))
        else:
            issues.append(f"{p.original_name}: {'; '.join(q.notes)}.")
    db.commit()
    if not good:
        _ask_for_photos(db, claim, issues or ["No photos were uploaded."])
        return

    # ---- 2-3. segmentation, batched over all usable photos ----
    images = [img for _, img in good]
    all_damages = segmentation.detect_damage_batch(images)
    all_parts = segmentation.detect_parts_batch(images)

    # ---- 5. matching ----
    work = [PhotoWork(p, img, d, pt, matching.match_damage_to_parts(d, pt))
            for (p, img), d, pt in zip(good, all_damages, all_parts)]

    # ---- 4. plate and VIN (most likely photos first, stop when confident) ----
    plate = _scan(_plate_order(work), ocr.read_plate, settings.PLATE_EARLY_STOP_CONF)
    vin = _scan(_vin_candidates(work), ocr.read_vin, settings.VIN_EARLY_STOP_CONF)
    claim.plate_number, claim.plate_confidence = (plate if plate else (None, None))
    claim.vin, claim.vin_confidence = (vin if vin else (None, None))

    all_matches = [m for w in work for m in w.matches]
    for w in work:
        for m in w.matches:
            db.add(Finding(
                claim_id=claim.id, photo_id=w.photo.id, part=m.part, damage_type=m.damage.label,
                severity=m.severity, confidence=round(m.damage.confidence, 4),
                part_confidence=None if m.part_confidence is None else round(m.part_confidence, 4),
                overlap_ratio=m.overlap_ratio, part_damage_ratio=m.part_damage_ratio,
                bbox=[round(v, 1) for v in m.damage.bbox],
            ))
    db.commit()

    # ---- 6. confidence check ----
    decision = confidence.evaluate(all_matches, len(good))
    claim.overall_confidence = decision.overall
    if not decision.ok:
        _ask_for_photos(db, claim, issues + decision.reasons)
        return

    # ---- 7. draft report ----
    out_dir = settings.ANNOTATED_DIR / claim.id
    out_dir.mkdir(parents=True, exist_ok=True)
    for w in work:
        annotated = annotate.draw(w.image, w.matches)
        target = out_dir / f"{w.photo.id}.jpg"
        cv2.imwrite(str(target), annotated, [cv2.IMWRITE_JPEG_QUALITY, 88])
        w.photo.annotated_path = str(target.relative_to(settings.DATA_DIR))
    db.commit()

    db.refresh(claim)
    claim.summary = report.build_summary(list(claim.findings))
    report.write_report(claim)
    claim.message = "Report drafted. Please review and approve." if not issues else (
        "Report drafted from the usable photos. Some photos were skipped: " + " ".join(issues))
    claim.status = STATUS_READY
    db.commit()


def run_pipeline(claim_id: str) -> None:
    """Entry point used by the job worker."""
    db = SessionLocal()
    try:
        _run(db, claim_id)
    except Exception as exc:
        log.exception("pipeline failed for claim %s", claim_id)
        db.rollback()
        claim = db.get(Claim, claim_id)
        if claim is not None:
            claim.status = STATUS_FAILED
            claim.message = f"Processing failed: {type(exc).__name__}: {exc}"
            db.commit()
    finally:
        db.close()

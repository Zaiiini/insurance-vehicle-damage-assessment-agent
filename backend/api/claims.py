"""Claim routes.

Who can do what
- claimant (policyholder): file a claim, list/see *their own* claims, add photos when asked, download the final
  report once the claim is decided. Before the decision they see a preliminary Part / Damage list (the frozen AI
  output, no severity or confidence) and can report damage they think was missed. The Safety & next steps PDF is
  available as soon as the photos are processed.
- adjuster (insurer staff): see every claim, correct findings, accept / dismiss policyholder reports,
  approve / reject, re-send emails.
"""
import re
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

import auth
import jobs
from agent import labels, report, safety
from api import schemas
from api.uploads import save_photos, validate_email
from config import settings
from db.models import (CLOSED_STATUSES, REPORT_ACCEPTED, REPORT_DISMISSED, REPORT_PENDING, STATUS_APPROVED,
                       STATUS_FAILED, STATUS_NEEDS_PHOTOS, STATUS_PROCESSING, STATUS_READY, STATUS_REJECTED, Claim,
                       ClaimantReport, Finding, User)
from db.session import get_db

router = APIRouter(prefix="/claims", tags=["claims"])
meta_router = APIRouter(tags=["meta"])
media_router = APIRouter(tags=["media"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _media(path: Optional[str]) -> Optional[str]:
    return f"/media/{path.replace(chr(92), '/')}" if path else None


def _summary_fields(c: Claim) -> dict:
    return dict(
        id=c.id, status=c.status, claimant_name=c.claimant_name, claimant_email=c.claimant_email,
        plate_number=c.plate_number, vin=c.vin, overall_confidence=c.overall_confidence,
        photo_count=len(c.photos), finding_count=len(report.active(c.findings)),
        created_at=c.created_at, updated_at=c.updated_at,
    )


def to_summary(c: Claim) -> schemas.ClaimSummary:
    return schemas.ClaimSummary(**_summary_fields(c))


def _safety_available(c: Claim) -> bool:
    return c.status not in (STATUS_PROCESSING,) and bool(c.photos)


def to_detail(c: Claim, job_state: Optional[str] = None) -> schemas.ClaimDetail:
    advice = safety.advice_for_claim(c) if _safety_available(c) else None
    return schemas.ClaimDetail(
        **_summary_fields(c),
        summary=c.summary, message=c.message, missing_items=c.missing_items or [],
        plate_confidence=c.plate_confidence, vin_confidence=c.vin_confidence,
        report_url=f"/claims/{c.id}/report" if c.report_path else None,
        reviewer_notes=c.reviewer_notes, approved_at=c.approved_at, rejected_at=c.rejected_at,
        decided_by=c.decided_by.name if c.decided_by else None,
        job_state=job_state, email_status=c.email_status,
        drive_verdict=advice.verdict if advice else None,
        drive_headline=advice.headline if advice else None,
        drive_reason=advice.reason if advice else None,
        safety_url=f"/claims/{c.id}/safety" if advice else None,
        reports=[
            schemas.ReportOut(id=r.id, part=r.part, damage_type=r.damage_type, note=r.note, photo_id=r.photo_id,
                              status=r.status, decision_note=r.decision_note, created_at=r.created_at,
                              reviewed_at=r.reviewed_at)
            for r in c.reports
        ],
        photos=[
            schemas.PhotoOut(
                id=p.id, original_name=p.original_name, url=_media(p.path), annotated_url=_media(p.annotated_path),
                width=p.width, height=p.height, blur_score=p.blur_score, brightness=p.brightness,
                quality_ok=p.quality_ok, quality_notes=p.quality_notes or [],
            ) for p in c.photos
        ],
        findings=[
            schemas.FindingOut(
                id=f.id, photo_id=f.photo_id, part=f.part, damage_type=f.damage_type, severity=f.severity,
                confidence=f.confidence, part_confidence=f.part_confidence, overlap_ratio=f.overlap_ratio,
                part_damage_ratio=f.part_damage_ratio, bbox=f.bbox or [],
                source=f.source or "model", rejected=bool(f.rejected), original=f.original,
            ) for f in c.findings
        ],
    )


def for_claimant(d: schemas.ClaimDetail) -> schemas.ClaimDetail:
    """What a policyholder may see: progress before the decision, the reviewed result after it.
    The AI draft, confidences and the adjuster's corrections stay internal."""
    decided = d.status in CLOSED_STATUSES
    upd = dict(overall_confidence=None, plate_confidence=None, vin_confidence=None, job_state=d.job_state,
               email_status=None)
    if not decided:
        upd.update(summary=None, finding_count=0, report_url=None, plate_number=None, vin=None,
                   findings=preliminary(d) if d.status in (STATUS_READY, STATUS_NEEDS_PHOTOS) else [])
        if d.status == STATUS_READY:
            upd["message"] = None                      # adjuster-facing text
        upd["photos"] = [p.model_copy(update={"annotated_url": None}) for p in d.photos]
    else:
        upd["findings"] = [f.model_copy(update=dict(confidence=0, part_confidence=None, overlap_ratio=None,
                                                    part_damage_ratio=None, original=None))
                           for f in d.findings if not f.rejected]
        upd["message"] = None
    return d.model_copy(update=upd)


def preliminary(d: schemas.ClaimDetail) -> List[schemas.FindingOut]:
    """The AI's own Part / Damage list as first produced, one row per pair.
    Frozen: adjuster edits, rejections and severities stay internal until the decision."""
    seen, out = set(), []
    for f in d.findings:
        if f.source != "model":
            continue
        part = (f.original or {}).get("part", f.part)
        damage = (f.original or {}).get("damage_type", f.damage_type)
        if (part, damage) in seen:
            continue
        seen.add((part, damage))
        out.append(schemas.FindingOut(id=f.id, photo_id=f.photo_id, part=part, damage_type=damage, severity="",
                                      confidence=0, source="model"))
    return out


def _get_claim(db: Session, claim_id: str) -> Claim:
    claim = db.scalars(
        select(Claim).where(Claim.id == claim_id).options(selectinload(Claim.photos), selectinload(Claim.findings),
                                                          selectinload(Claim.reports))
    ).first()
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    return claim


def _claim_for(db: Session, claim_id: str, user: User) -> Claim:
    claim = _get_claim(db, claim_id)
    auth.check_claim_access(user, claim)
    return claim


def _detail(db: Session, claim_id: str, user: User) -> schemas.ClaimDetail:
    db.expire_all()                     # re-read relationships after changes in this request
    d = to_detail(_get_claim(db, claim_id), jobs.job_state(db, claim_id))
    return d if auth.is_adjuster(user) else for_claimant(d)


def _require_reviewable(claim: Claim) -> None:
    if claim.status != STATUS_READY:
        raise HTTPException(status_code=409,
                            detail=f"Findings can only be changed while the claim is ready for review "
                                   f"(status is '{claim.status}')")


def _findings_changed(claim: Claim) -> None:
    claim.summary = report.build_summary(list(claim.findings))
    claim.report_stale = True           # PDF is rebuilt on next download / at the decision


# ------------------------------------------------------------------ claimant: create / photos

@router.post("", response_model=schemas.ClaimDetail, status_code=201)
async def create_claim(
    files: List[UploadFile] = File(..., description="Accident photos (repeat the field for several files)"),
    claimant_name: Optional[str] = Form(None, description="Defaults to the account name"),
    claimant_email: Optional[str] = Form(None, description="Where the decision is emailed; defaults to the account"),
    user: User = Depends(auth.require_claimant),
    db: Session = Depends(get_db),
):
    """Policyholder files a claim; the photos are saved and the agent is queued."""
    email = validate_email(claimant_email) or user.email
    name = (claimant_name or "").strip()[:200] or user.name
    claim = Claim(owner_id=user.id, claimant_name=name, claimant_email=email, status=STATUS_PROCESSING)
    db.add(claim)
    db.flush()                                   # assigns claim.id
    try:
        photos = await save_photos(claim.id, files)
    except Exception:
        db.rollback()
        raise
    db.add_all(photos)
    jobs.enqueue(db, jobs.KIND_PIPELINE, claim.id)
    db.commit()
    return _detail(db, claim.id, user)


@router.post("/{claim_id}/photos", response_model=schemas.ClaimDetail, status_code=202)
async def add_photos(claim_id: str, files: List[UploadFile] = File(...), user: User = Depends(auth.current_user),
                     db: Session = Depends(get_db)):
    """Add more photos (after the agent asked for them) and re-run the agent."""
    claim = _claim_for(db, claim_id, user)
    if claim.status in CLOSED_STATUSES:
        raise HTTPException(status_code=409, detail=f"Claim is already {claim.status}")
    if not auth.is_adjuster(user) and claim.status not in (STATUS_NEEDS_PHOTOS, STATUS_FAILED):
        # a re-run would discard the adjuster's review in progress
        raise HTTPException(status_code=409, detail="Photos can only be added when more photos are requested")
    photos = await save_photos(claim.id, files, already_stored=len(claim.photos))
    db.add_all(photos)
    claim.status = STATUS_PROCESSING
    claim.message = None
    jobs.enqueue(db, jobs.KIND_PIPELINE, claim.id)
    db.commit()
    return _detail(db, claim.id, user)


# ------------------------------------------------------------------ read

@router.get("", response_model=List[schemas.ClaimSummary])
def list_claims(
    response: Response,
    status: Optional[str] = Query(None, description="Filter by status"),
    q: Optional[str] = Query(None, max_length=100, description="Search claim id, claimant, email or plate"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(auth.current_user),
    db: Session = Depends(get_db),
):
    """Newest first; adjusters see all claims, claimants their own. Total in the X-Total-Count header."""
    conds = []
    if not auth.is_adjuster(user):
        conds.append(Claim.owner_id == user.id)
    if status:
        conds.append(Claim.status == status)
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        conds.append(func.lower(Claim.id).like(like) | func.lower(Claim.claimant_name).like(like)
                     | func.lower(Claim.claimant_email).like(like) | func.lower(Claim.plate_number).like(like))
    rows = db.scalars(
        select(Claim).where(*conds).order_by(Claim.created_at.desc()).limit(limit).offset(offset)
        .options(selectinload(Claim.photos), selectinload(Claim.findings))
    ).all()
    response.headers["X-Total-Count"] = str(db.scalar(select(func.count()).select_from(Claim).where(*conds)) or 0)
    out = [to_summary(c) for c in rows]
    if not auth.is_adjuster(user):
        out = [s.model_copy(update=dict(overall_confidence=None,
                                        **({} if s.status in CLOSED_STATUSES else
                                           dict(finding_count=0, plate_number=None, vin=None))))
               for s in out]
    return out


@router.get("/stats", response_model=schemas.ClaimStats)
def claim_stats(user: User = Depends(auth.require_adjuster), db: Session = Depends(get_db)):
    """Counts per status for the adjuster dashboard."""
    rows = db.execute(select(Claim.status, func.count()).group_by(Claim.status)).all()
    return schemas.ClaimStats(by_status={s: n for s, n in rows}, total=sum(n for _, n in rows))


@router.get("/{claim_id}", response_model=schemas.ClaimDetail)
def get_claim(claim_id: str, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """Full claim (the frontend polls this while status = processing)."""
    claim = _claim_for(db, claim_id, user)
    d = to_detail(claim, jobs.job_state(db, claim_id))
    return d if auth.is_adjuster(user) else for_claimant(d)


@router.get("/{claim_id}/report")
def download_report(claim_id: str, inline: bool = Query(False, description="Open in the browser instead of saving"),
                    user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    claim = _claim_for(db, claim_id, user)
    if not claim.report_path or (not auth.is_adjuster(user) and claim.status not in CLOSED_STATUSES):
        raise HTTPException(status_code=404, detail="Report not available yet")
    if claim.report_stale or not (settings.DATA_DIR / claim.report_path).exists():
        report.write_report(claim)               # reflect reviewer edits
        db.commit()
    return FileResponse(settings.DATA_DIR / claim.report_path, media_type="application/pdf",
                        filename=f"damage-report-{claim.id}.pdf",
                        content_disposition_type="inline" if inline else "attachment",
                        headers={"Cache-Control": "no-store"})


@router.get("/{claim_id}/safety")
def download_safety(claim_id: str, inline: bool = Query(False, description="Open in the browser instead of saving"),
                    user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """Safety & next steps advice for the policyholder (fixed rules, built on request)."""
    claim = _claim_for(db, claim_id, user)
    if not _safety_available(claim):
        raise HTTPException(status_code=404, detail="Safety advice is available once your photos have been checked")
    pdf = safety.build_pdf(claim, safety.advice_for_claim(claim))
    disposition = "inline" if inline else "attachment"
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'{disposition}; filename="safety-next-steps-{claim.id[:8]}.pdf"',
        "Cache-Control": "no-store"})


# ------------------------------------------------------------------ policyholder: report missed damage

MAX_REPORTS = 20


@router.post("/{claim_id}/reports", response_model=schemas.ClaimDetail, status_code=201)
def add_report(claim_id: str, payload: schemas.ReportCreate, user: User = Depends(auth.require_claimant),
               db: Session = Depends(get_db)):
    """Policyholder says: this part has this damage too. An adjuster accepts or dismisses it."""
    claim = _claim_for(db, claim_id, user)
    if claim.status not in (STATUS_READY, STATUS_NEEDS_PHOTOS):
        raise HTTPException(status_code=409, detail="You can report damage while your claim is being reviewed")
    if len(claim.reports) >= MAX_REPORTS:
        raise HTTPException(status_code=409, detail=f"A claim can have at most {MAX_REPORTS} reports")
    part, damage = payload.part.strip(), payload.damage_type.strip()
    if part not in labels.PARTS or part == "unidentified" or damage not in labels.DAMAGE_TYPES:
        raise HTTPException(status_code=422, detail="Choose a part and a damage type from the list")
    if payload.photo_id and not any(p.id == payload.photo_id for p in claim.photos):
        raise HTTPException(status_code=422, detail="photo_id does not belong to this claim")
    if any(r.part == part and r.damage_type == damage and r.status != REPORT_DISMISSED for r in claim.reports):
        raise HTTPException(status_code=409, detail="You have already reported this")
    db.add(ClaimantReport(claim_id=claim.id, photo_id=payload.photo_id, part=part, damage_type=damage,
                          note=(payload.note or "").strip() or None))
    db.commit()
    return _detail(db, claim.id, user)


@router.post("/{claim_id}/reports/{report_id}/review", response_model=schemas.ClaimDetail)
def review_report(claim_id: str, report_id: int, payload: schemas.ReportReview,
                  user: User = Depends(auth.require_adjuster), db: Session = Depends(get_db)):
    """Accept (adds it as a finding, with the severity the adjuster chooses) or dismiss (with an optional reason)."""
    claim = _get_claim(db, claim_id)
    _require_reviewable(claim)
    r = next((x for x in claim.reports if x.id == report_id), None)
    if r is None:
        raise HTTPException(status_code=404, detail="Report not found")
    if r.status != REPORT_PENDING:
        raise HTTPException(status_code=409, detail=f"Report is already {r.status}")
    if payload.action == "accept":
        if not payload.severity:
            raise HTTPException(status_code=422, detail="Choose a severity to accept the report")
        photo = next((p for p in claim.photos if p.id == r.photo_id), None) \
            or next((p for p in claim.photos if p.quality_ok), None) or (claim.photos[0] if claim.photos else None)
        if photo is None:
            raise HTTPException(status_code=409, detail="Claim has no photos")
        f = Finding(claim_id=claim.id, photo_id=photo.id, part=r.part, damage_type=r.damage_type,
                    severity=payload.severity, confidence=1.0, source="claimant", bbox=[])
        db.add(f)
        db.flush()
        r.finding_id = f.id
        r.status = REPORT_ACCEPTED
    else:
        r.status = REPORT_DISMISSED
    r.decision_note = (payload.note or "").strip() or None
    r.reviewed_by_id = user.id
    r.reviewed_at = _now()
    db.flush()
    db.refresh(claim)
    _findings_changed(claim)
    db.commit()
    return _detail(db, claim.id, user)


# ------------------------------------------------------------------ adjuster: findings

@router.patch("/{claim_id}/findings/{finding_id}", response_model=schemas.ClaimDetail)
def update_finding(claim_id: str, finding_id: int, payload: schemas.FindingUpdate,
                   user: User = Depends(auth.require_adjuster), db: Session = Depends(get_db)):
    """Correct a finding (part, damage type, severity) or reject / restore it."""
    claim = _get_claim(db, claim_id)
    _require_reviewable(claim)
    f = next((x for x in claim.findings if x.id == finding_id), None)
    if f is None:
        raise HTTPException(status_code=404, detail="Finding not found")

    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    edits = {k: v.strip() if isinstance(v, str) else v for k, v in changes.items() if k != "rejected"}
    edits = {k: v for k, v in edits.items() if getattr(f, k) != v}
    if edits and f.source == "model" and f.original is None:
        f.original = {"part": f.part, "damage_type": f.damage_type, "severity": f.severity}
    for k, v in edits.items():
        setattr(f, k, v)
    if "rejected" in changes:
        f.rejected = changes["rejected"]
    _findings_changed(claim)
    db.commit()
    return _detail(db, claim.id, user)


@router.post("/{claim_id}/findings", response_model=schemas.ClaimDetail, status_code=201)
def add_finding(claim_id: str, payload: schemas.FindingCreate, user: User = Depends(auth.require_adjuster),
                db: Session = Depends(get_db)):
    """Add damage the model missed."""
    claim = _get_claim(db, claim_id)
    _require_reviewable(claim)
    if not any(p.id == payload.photo_id for p in claim.photos):
        raise HTTPException(status_code=422, detail="photo_id does not belong to this claim")
    db.add(Finding(claim_id=claim.id, photo_id=payload.photo_id, part=payload.part.strip(),
                   damage_type=payload.damage_type.strip(), severity=payload.severity,
                   confidence=1.0, source="reviewer", bbox=[]))
    db.flush()
    db.refresh(claim)
    _findings_changed(claim)
    db.commit()
    return _detail(db, claim.id, user)


# ------------------------------------------------------------------ adjuster: decision

def _decide(db: Session, claim: Claim, user: User, send_email: bool) -> None:
    claim.decided_by_id = user.id
    claim.email_status = "pending" if send_email and claim.claimant_email else "skipped"
    claim.summary = report.build_summary(list(claim.findings))
    db.flush()
    db.refresh(claim)                            # load decided_by for the PDF
    if claim.report_path:
        report.write_report(claim)               # final PDF: shows the decision, not "DRAFT"
    if claim.email_status == "pending":
        jobs.enqueue(db, jobs.KIND_EMAIL, claim.id)
    db.commit()


@router.post("/{claim_id}/approve", response_model=schemas.ClaimDetail)
def approve_claim(claim_id: str, payload: Optional[schemas.ApproveRequest] = Body(None),
                  user: User = Depends(auth.require_adjuster), db: Session = Depends(get_db)):
    """Adjuster approval; the final report is generated and the summary email is queued."""
    payload = payload or schemas.ApproveRequest()
    claim = _get_claim(db, claim_id)
    if claim.status in CLOSED_STATUSES:
        raise HTTPException(status_code=409, detail=f"Claim is already {claim.status}")
    if claim.status != STATUS_READY:
        raise HTTPException(status_code=409, detail=f"Claim cannot be approved while status is '{claim.status}'")
    pending = sum(r.status == REPORT_PENDING for r in claim.reports)
    if pending:
        raise HTTPException(status_code=409, detail=f"Accept or dismiss the {pending} damage report(s) from the "
                                                    "policyholder before approving")
    claim.status = STATUS_APPROVED
    claim.approved_at = _now()
    claim.reviewer_notes = payload.reviewer_notes
    _decide(db, claim, user, payload.send_email)
    return _detail(db, claim.id, user)


@router.post("/{claim_id}/reject", response_model=schemas.ClaimDetail)
def reject_claim(claim_id: str, payload: schemas.RejectRequest, user: User = Depends(auth.require_adjuster),
                 db: Session = Depends(get_db)):
    """Reject the claim with a reason (e.g. damage not covered, suspected fraud, wrong vehicle)."""
    claim = _get_claim(db, claim_id)
    if claim.status in CLOSED_STATUSES:
        raise HTTPException(status_code=409, detail=f"Claim is already {claim.status}")
    if claim.status not in (STATUS_READY, STATUS_NEEDS_PHOTOS, STATUS_FAILED):
        raise HTTPException(status_code=409, detail=f"Claim cannot be rejected while status is '{claim.status}'")
    for r in claim.reports:
        if r.status == REPORT_PENDING:
            r.status, r.decision_note, r.reviewed_by_id, r.reviewed_at = (REPORT_DISMISSED, "Claim was not approved",
                                                                         user.id, _now())
    claim.status = STATUS_REJECTED
    claim.rejected_at = _now()
    claim.reviewer_notes = payload.reason.strip()
    _decide(db, claim, user, payload.send_email)
    return _detail(db, claim.id, user)


@router.post("/{claim_id}/email", response_model=schemas.ClaimDetail, status_code=202)
def resend_email(claim_id: str, user: User = Depends(auth.require_adjuster), db: Session = Depends(get_db)):
    """Re-send the decision email (e.g. after SMTP was configured or a send failed)."""
    claim = _get_claim(db, claim_id)
    if claim.status not in CLOSED_STATUSES:
        raise HTTPException(status_code=409, detail="Only approved or rejected claims can be emailed")
    if not claim.claimant_email:
        raise HTTPException(status_code=422, detail="This claim has no email address")
    if claim.report_path:
        report.write_report(claim)               # claims decided before final PDFs existed still say "DRAFT"
    claim.email_status = "pending"
    jobs.enqueue(db, jobs.KIND_EMAIL, claim.id)
    db.commit()
    return _detail(db, claim.id, user)


@meta_router.get("/meta/labels", response_model=schemas.Labels)
def get_labels(_: User = Depends(auth.current_user)):
    """Part / damage / severity choices (reviewer edits, policyholder damage reports)."""
    return schemas.Labels(parts=labels.PARTS, damage_types=labels.DAMAGE_TYPES, severities=labels.SEVERITIES)


# ------------------------------------------------------------------ photos (signed-in owner or adjuster only)

_ID = re.compile(r"^[0-9a-f]{32}$")
_FILE = re.compile(r"^[0-9a-f]{32}\.(jpg|jpeg|png|webp|bmp)$")


@media_router.get("/media/{kind}/{claim_id}/{filename}")
def get_media(kind: str, claim_id: str, filename: str, user: User = Depends(auth.current_user),
              db: Session = Depends(get_db)):
    if kind not in ("uploads", "annotated") or not _ID.match(claim_id) or not _FILE.match(filename.lower()):
        raise HTTPException(status_code=404, detail="Not found")
    claim = _claim_for(db, claim_id, user)
    if kind == "annotated" and not auth.is_adjuster(user) and claim.status not in CLOSED_STATUSES:
        raise HTTPException(status_code=404, detail="Not found")
    path = (settings.UPLOAD_DIR if kind == "uploads" else settings.ANNOTATED_DIR) / claim_id / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})

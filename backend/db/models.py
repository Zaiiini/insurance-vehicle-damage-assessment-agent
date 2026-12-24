"""ORM tables: users, sessions, claims, photos, findings, jobs."""
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base

# Claim lifecycle
STATUS_CREATED = "created"
STATUS_PROCESSING = "processing"
STATUS_NEEDS_PHOTOS = "needs_photos"
STATUS_READY = "ready_for_review"
STATUS_APPROVED = "approved"
STATUS_FAILED = "failed"
STATUS_REJECTED = "rejected"
CLOSED_STATUSES = (STATUS_APPROVED, STATUS_REJECTED)


# Roles
ROLE_CLAIMANT = "claimant"      # policyholder: files and follows their own claims
ROLE_ADJUSTER = "adjuster"      # insurer staff: reviews, corrects and decides every claim
ROLES = (ROLE_CLAIMANT, ROLE_ADJUSTER)


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)   # stored lower-case
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default=ROLE_CLAIMANT)
    password_hash: Mapped[str] = mapped_column(String(300))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuthSession(Base):
    """Login session. Only a SHA-256 of the cookie token is stored, so a leaked DB cannot be replayed."""
    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    # Claimant account that filed the claim (NULL for claims created before accounts existed)
    owner_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    # Adjuster who approved / rejected it
    decided_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=STATUS_CREATED, index=True)
    claimant_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    claimant_email: Mapped[Optional[str]] = mapped_column(String(320), nullable=True)

    plate_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    plate_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    vin: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    vin_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    overall_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)       # "Ask for photos" text / error
    missing_items: Mapped[list] = mapped_column(JSON, default=list)            # list[str]
    report_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    # True after a reviewer edit: the PDF is rebuilt on the next download
    report_stale: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    reviewer_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    email_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # pending|sent|logged|skipped|failed

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    owner: Mapped[Optional[User]] = relationship(foreign_keys=[owner_id])
    decided_by: Mapped[Optional[User]] = relationship(foreign_keys=[decided_by_id])
    photos: Mapped[List["Photo"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", order_by="Photo.created_at"
    )
    reports: Mapped[List["ClaimantReport"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", order_by="ClaimantReport.id"
    )
    findings: Mapped[List["Finding"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", order_by="Finding.id"
    )


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(String(500))                             # relative to DATA_DIR
    annotated_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    blur_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    brightness: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quality_ok: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    quality_notes: Mapped[list] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    claim: Mapped[Claim] = relationship(back_populates="photos")
    findings: Mapped[List["Finding"]] = relationship(back_populates="photo", cascade="all, delete-orphan")


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    photo_id: Mapped[str] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), index=True)

    part: Mapped[str] = mapped_column(String(100))                 # matched car part, or "unidentified"
    damage_type: Mapped[str] = mapped_column(String(100))
    severity: Mapped[str] = mapped_column(String(20))              # minor | moderate | severe
    confidence: Mapped[float] = mapped_column(Float)               # damage detection confidence
    part_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    overlap_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)       # damage area inside part
    part_damage_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)   # share of part damaged
    bbox: Mapped[list] = mapped_column(JSON, default=list)         # [x1, y1, x2, y2] in pixels

    # Reviewer corrections (kept so model output vs. human decision can be compared / used for training)
    source: Mapped[str] = mapped_column(String(20), default="model", server_default="model")  # model | reviewer
    rejected: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    original: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # model values before the first edit

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    claim: Mapped[Claim] = relationship(back_populates="findings")
    photo: Mapped[Photo] = relationship(back_populates="findings")


# Damage the policyholder says the AI missed; an adjuster accepts (-> becomes a Finding) or dismisses it
REPORT_PENDING = "pending"
REPORT_ACCEPTED = "accepted"
REPORT_DISMISSED = "dismissed"


class ClaimantReport(Base):
    __tablename__ = "claimant_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    photo_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)   # photo that shows it, if any
    part: Mapped[str] = mapped_column(String(100))
    damage_type: Mapped[str] = mapped_column(String(100))
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=REPORT_PENDING, server_default=REPORT_PENDING)
    decision_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)    # why it was dismissed
    finding_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)    # finding created on accept
    reviewed_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    claim: Mapped[Claim] = relationship(back_populates="reports")


# Background job queue (processed by worker.py)
JOB_QUEUED = "queued"
JOB_RUNNING = "running"
JOB_DONE = "done"
JOB_FAILED = "failed"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(20))                  # pipeline | email
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default=JOB_QUEUED, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    locked_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

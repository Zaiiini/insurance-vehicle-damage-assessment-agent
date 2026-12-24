from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

Severity = Literal["minor", "moderate", "severe"]


class PhotoOut(BaseModel):
    id: str
    original_name: str
    url: str
    annotated_url: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    blur_score: Optional[float] = None
    brightness: Optional[float] = None
    quality_ok: Optional[bool] = None
    quality_notes: List[str] = []


class FindingOut(BaseModel):
    id: int
    photo_id: str
    part: str
    damage_type: str
    severity: str
    confidence: float
    part_confidence: Optional[float] = None
    overlap_ratio: Optional[float] = None
    part_damage_ratio: Optional[float] = None
    bbox: List[float] = []
    source: str = "model"                 # model | reviewer
    rejected: bool = False
    original: Optional[dict] = None       # model output before the reviewer edited it


class ClaimSummary(BaseModel):
    id: str
    status: str
    claimant_name: Optional[str] = None
    claimant_email: Optional[str] = None
    plate_number: Optional[str] = None
    vin: Optional[str] = None
    overall_confidence: Optional[float] = None
    photo_count: int
    finding_count: int
    created_at: datetime
    updated_at: datetime


class ReportOut(BaseModel):
    """Damage the policyholder reported themselves (pending until an adjuster accepts or dismisses it)."""
    id: int
    part: str
    damage_type: str
    note: Optional[str] = None
    photo_id: Optional[str] = None
    status: str                           # pending | accepted | dismissed
    decision_note: Optional[str] = None
    created_at: datetime
    reviewed_at: Optional[datetime] = None


class ClaimDetail(ClaimSummary):
    summary: Optional[str] = None
    message: Optional[str] = None
    missing_items: List[str] = []
    plate_confidence: Optional[float] = None
    vin_confidence: Optional[float] = None
    report_url: Optional[str] = None
    reviewer_notes: Optional[str] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    decided_by: Optional[str] = None      # adjuster's name
    job_state: Optional[str] = None       # queued | running | None (pipeline job)
    email_status: Optional[str] = None
    photos: List[PhotoOut] = []
    findings: List[FindingOut] = []
    reports: List[ReportOut] = []
    # "Can I drive?" from the fixed safety rules; safety_url = the Safety & next steps PDF
    drive_verdict: Optional[str] = None   # ok | care | stop
    drive_headline: Optional[str] = None
    drive_reason: Optional[str] = None
    safety_url: Optional[str] = None


class ApproveRequest(BaseModel):
    reviewer_notes: Optional[str] = None
    send_email: bool = True


class RejectRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=2000)
    send_email: bool = True


class FindingUpdate(BaseModel):
    """Only the fields that are sent are changed."""
    part: Optional[str] = Field(None, min_length=1, max_length=100)
    damage_type: Optional[str] = Field(None, min_length=1, max_length=100)
    severity: Optional[Severity] = None
    rejected: Optional[bool] = None


class FindingCreate(BaseModel):
    photo_id: str
    part: str = Field(..., min_length=1, max_length=100)
    damage_type: str = Field(..., min_length=1, max_length=100)
    severity: Severity


class Labels(BaseModel):
    parts: List[str]
    damage_types: List[str]
    severities: List[str]


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    role: str                           # claimant | adjuster


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=8, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=320)
    password: str = Field(..., max_length=200)
    portal: Literal["claimant", "adjuster"] = "claimant"   # policyholder or staff sign-in page


class ClaimStats(BaseModel):
    by_status: dict
    total: int


class StaffRegisterRequest(RegisterRequest):
    invite_code: str = Field(..., min_length=1, max_length=200)


class AuthConfig(BaseModel):
    claimant_signup: bool
    staff_signup: bool


class ReportCreate(BaseModel):
    part: str = Field(..., min_length=1, max_length=100)
    damage_type: str = Field(..., min_length=1, max_length=100)
    note: Optional[str] = Field(None, max_length=500)
    photo_id: Optional[str] = None


class ReportReview(BaseModel):
    action: Literal["accept", "dismiss"]
    severity: Optional[Severity] = None   # required to accept
    note: Optional[str] = Field(None, max_length=500)   # reason, shown to the policyholder when dismissed

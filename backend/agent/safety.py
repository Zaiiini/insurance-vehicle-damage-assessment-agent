"""Builds the "Safety & next steps" advice for a claim (fixed rules, no LLM) and renders it as a PDF.

evaluate(findings) -> Advice  : which rules apply and the overall "can I drive?" verdict
build_pdf(claim, advice) -> bytes
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import escape
from io import BytesIO
from typing import List, Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from agent import safety_rules as R
from config import settings
from db.models import STATUS_APPROVED, STATUS_NEEDS_PHOTOS, STATUS_READY, STATUS_REJECTED, Claim

_GROUP_OF = {part: group for group, parts in R.PART_GROUPS.items() for part in parts}


def _norm(label: str) -> str:
    return (label or "").strip().lower().replace("_", "-").replace(" ", "-")


def _matches(rule: dict, damage: str, group: str, severity: str) -> bool:
    w = rule["when"]
    return (("damage" not in w or damage in w["damage"])
            and ("groups" not in w or group in w["groups"])
            and ("severity" not in w or severity in w["severity"]))


def rule_for(part: str, damage_type: str, severity: str) -> dict:
    damage = (damage_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    group = _GROUP_OF.get(_norm(part), "other")
    return next(r for r in R.RULES if _matches(r, damage, group, (severity or "").lower()))


@dataclass
class Advice:
    verdict: str                                  # ok | care | stop
    headline: str                                 # VERDICT_TEXT
    reason: str                                   # why (from the worst rule)
    items: List[dict] = field(default_factory=list)   # applicable rules, worst first, no duplicates
    rules_version: str = R.RULES_VERSION


def evaluate(findings) -> Advice:
    """findings: objects with part / damage_type / severity (rejected ones must already be removed)."""
    rules = {}
    for f in findings:
        r = rule_for(f.part, f.damage_type, f.severity)
        rules.setdefault(r["id"], r)
    items = list(rules.values()) or [R.NO_DAMAGE]
    items.sort(key=lambda r: -R.VERDICT_ORDER.index(r["verdict"]))
    worst = items[0]
    return Advice(worst["verdict"], R.VERDICT_TEXT[worst["verdict"]], worst["reason"], items)


# ---------------------------------------------------------------- contact details

def contact_lines() -> List[tuple]:
    rows = []
    if settings.EMERGENCY_NUMBER:
        rows.append(("Emergency (injuries, fire, danger)", settings.EMERGENCY_NUMBER))
    if settings.POLICE_NUMBER:
        rows.append(("Police", settings.POLICE_NUMBER))
    if settings.HIGHWAY_POLICE_NUMBER:
        rows.append(("Motorway / highway police", settings.HIGHWAY_POLICE_NUMBER))
    if settings.ROADSIDE_HELPLINE:
        rows.append(("Roadside assistance and towing", settings.ROADSIDE_HELPLINE))
    claims = settings.CLAIMS_HELPLINE or "see your policy documents"
    hours = f" ({settings.HELPLINE_HOURS})" if settings.HELPLINE_HOURS and settings.CLAIMS_HELPLINE else ""
    rows.append((f"{settings.COMPANY_NAME} claims helpline", claims + hours))
    return rows


def next_steps(claim: Claim) -> List[str]:
    if claim.status == STATUS_APPROVED:
        return [
            "Your claim is approved. Take your car to a garage approved by your insurer and quote your claim number.",
            "Show the garage the damage report. They will contact us before starting any extra work.",
            "Keep the repair invoice and any receipts.",
        ]
    if claim.status == STATUS_REJECTED:
        return [
            "Your claim was not approved. The reason is on your claim page and in your decision email.",
            f"If you think something was missed, contact the claims helpline within {settings.APPEAL_DAYS} days "
            "and ask for a review. Quote your claim number.",
        ]
    if claim.status == STATUS_NEEDS_PHOTOS:
        return [
            "We need a few more photos to finish your assessment. Add them on your claim page.",
            "This advice is based on the photos we have so far and may change.",
            "Once the photos are complete, an adjuster reviews your claim.",
        ]
    if claim.status == STATUS_READY:
        return [
            "An insurance adjuster is now reviewing your claim. You do not need to do anything.",
            "If you notice damage we missed, report it on your claim page.",
            "You will get the decision by email. Do not start repairs before then.",
        ]
    return ["We are still checking your photos. Your claim page updates on its own."]


# ---------------------------------------------------------------- PDF

_BAND = {
    R.STOP: (colors.HexColor("#fdeceb"), colors.HexColor("#b3261e")),
    R.CARE: (colors.HexColor("#fff3dc"), colors.HexColor("#8a5200")),
    R.OK: (colors.HexColor("#e3f4ea"), colors.HexColor("#1e7a46")),
}
_INK = colors.HexColor("#1b1f2a")
_MUTED = colors.HexColor("#5f6676")
_LINE = colors.HexColor("#e1e4ea")


def _styles():
    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=10.5, leading=15,
                          textColor=_INK, alignment=TA_LEFT)
    return {
        "title": ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=19, leading=23,
                                spaceAfter=2),
        "sub": ParagraphStyle("sub", parent=body, textColor=_MUTED, fontSize=10),
        "h2": ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=12.5, leading=16,
                             spaceBefore=10, spaceAfter=4),
        "h3": ParagraphStyle("h3", parent=body, fontName="Helvetica-Bold", fontSize=10.5, spaceBefore=4),
        "body": body,
        "small": ParagraphStyle("small", parent=body, fontSize=8.5, leading=12, textColor=_MUTED),
        "bullet": ParagraphStyle("bullet", parent=body, leftIndent=12, bulletIndent=2, spaceAfter=2),
        "verdict": ParagraphStyle("verdict", parent=body, fontName="Helvetica-Bold", fontSize=14, leading=18),
    }


def _bullets(items, st, numbered=False):
    return [Paragraph(escape(t), st["bullet"], bulletText=f"{i}." if numbered else "•")
            for i, t in enumerate(items, 1)]


def _box(flowables, bg, border, pad=8):
    t = Table([[flowables]], colWidths=[174 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg), ("BOX", (0, 0), (-1, -1), 0.8, border),
        ("LEFTPADDING", (0, 0), (-1, -1), pad + 2), ("RIGHTPADDING", (0, 0), (-1, -1), pad + 2),
        ("TOPPADDING", (0, 0), (-1, -1), pad), ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
    ]))
    return t


def build_pdf(claim: Claim, advice: Advice) -> bytes:
    st = _styles()
    buf = BytesIO()
    ref = f"CLM-{claim.id[:8].upper()}"
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Safety and next steps {ref}", author=settings.COMPANY_NAME)

    plate = f" · Plate {escape(claim.plate_number)}" if claim.plate_number else ""
    story = [
        Paragraph("Safety and next steps", st["title"]),
        Paragraph(f"Claim {ref}{plate} · {datetime.now(timezone.utc):%d %b %Y}", st["sub"]),
        Spacer(1, 6 * mm),
    ]

    # 1. Are you safe? (the only emphasised box besides the verdict)
    contacts = Table([[Paragraph(escape(a), st["body"]), Paragraph(f"<b>{escape(b)}</b>", st["body"])]
                      for a, b in contact_lines()], colWidths=[95 * mm, 69 * mm])
    contacts.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    story.append(_box([
        Paragraph("First: are you safe?", st["h3"]),
        Paragraph("If anyone is hurt, or the car is in a dangerous place, call emergency services before "
                  "anything else. Move to a safe spot away from traffic and switch on your hazard lights.", st["body"]),
        Spacer(1, 3 * mm), contacts,
    ], colors.white, _LINE))
    story.append(Spacer(1, 5 * mm))

    # 2. Can I drive?
    bg, fg = _BAND[advice.verdict]
    story.append(_box([
        Paragraph("Can I drive my car?", st["h3"]),
        Paragraph(f'<font color="#{fg.hexval()[2:]}">{escape(advice.headline)}</font>', st["verdict"]),
        Paragraph(escape(advice.reason), st["body"]),
    ], bg, fg))

    # 3. What to do about each problem
    story.append(Paragraph("What to do now", st["h2"]))
    for r in advice.items:
        story.append(KeepTogether([Paragraph(escape(r["title"]), st["h3"]), *_bullets(r["steps"], st)]))

    # 4. Warning signs a photo cannot show
    story.append(Paragraph("Stop driving straight away if you notice", st["h2"]))
    story += _bullets(R.WARNING_SIGNS, st)
    story.append(Paragraph("Photos cannot show hidden mechanical damage. If any of these happen, park safely and call "
                           "roadside assistance.", st["small"]))

    # 5. Please don't / 6. keep these / 7. next steps
    story.append(Paragraph("Please do not", st["h2"]))
    story += _bullets(R.DONTS, st)
    story.append(Paragraph("Keep these", st["h2"]))
    story += _bullets(R.KEEP, st)
    story.append(Paragraph("What happens next", st["h2"]))
    story += _bullets(next_steps(claim), st, numbered=True)

    # 8. footer
    story += [
        Spacer(1, 6 * mm),
        Paragraph(f"Quote your claim number <b>{ref}</b> whenever you contact us.", st["body"]),
        Spacer(1, 3 * mm),
        Paragraph("This guidance is based on photos only and is not a mechanical inspection. A qualified mechanic "
                  "should check the vehicle. It is not a claim decision. "
                  f"Safety rules version {escape(advice.rules_version)}.", st["small"]),
    ]
    doc.build(story)
    return buf.getvalue()


def advice_for_claim(claim: Claim, findings: Optional[list] = None) -> Advice:
    from agent.report import active

    return evaluate(active(findings if findings is not None else list(claim.findings)))

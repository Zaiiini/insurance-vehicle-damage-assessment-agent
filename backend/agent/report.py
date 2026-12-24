"""Step 7: build the PDF damage report."""
from html import escape
from pathlib import Path
from typing import List

import cv2
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import settings
from db.models import STATUS_APPROVED, STATUS_REJECTED, Claim, Finding, Photo


def pretty(name: str) -> str:
    return name.replace("_", " ").replace("-", " ").strip().capitalize()


def active(findings: List[Finding]) -> List[Finding]:
    """Findings that count: everything the reviewer has not rejected."""
    return [f for f in findings if not f.rejected]


def _date(dt) -> str:
    return dt.strftime("%Y-%m-%d %H:%M UTC") if dt else "-"


def build_summary(findings: List[Finding]) -> str:
    findings = active(findings)
    if not findings:
        return "No visible damage was detected in the submitted photos."
    parts = {}
    order = {"minor": 0, "moderate": 1, "severe": 2}
    for f in findings:
        if f.part not in parts or order[f.severity] > order[parts[f.part]]:
            parts[f.part] = f.severity
    items = ", ".join(f"{pretty(p)} ({s})" for p, s in parts.items())
    return f"{len(findings)} damage finding(s) across {len(parts)} area(s): {items}."


def write_report(claim: Claim) -> Path:
    """(Re)build the claim's PDF from its current state and store the path on the claim (caller commits)."""
    pdf = build_pdf(claim, list(claim.photos), list(claim.findings), settings.REPORT_DIR / f"{claim.id}.pdf")
    claim.report_path = str(pdf.relative_to(settings.DATA_DIR))
    claim.report_stale = False
    return pdf


def _status_line(claim: Claim) -> str:
    who = claim.decided_by.name if claim.decided_by else "claims reviewer"
    if claim.status == STATUS_APPROVED:
        return f"APPROVED by {who} on {_date(claim.approved_at)}"
    if claim.status == STATUS_REJECTED:
        return f"REJECTED by {who} on {_date(claim.rejected_at)}"
    return "DRAFT - pending human review"


def build_pdf(claim: Claim, photos: List[Photo], findings: List[Finding], out_path: Path) -> Path:
    findings = active(findings)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title=f"Damage report {claim.id}")
    story = [Paragraph("Vehicle Damage Assessment Report", styles["Title"])]

    info = [
        ["Claim number", f"CLM-{claim.id[:8].upper()}"],
        ["Claimant", claim.claimant_name or "-"],
        ["Plate", claim.plate_number or "not read"],
        ["VIN", claim.vin or "not read"],
        ["Overall confidence", f"{(claim.overall_confidence or 0) * 100:.0f}%"],
        ["Status", _status_line(claim)],
    ]
    if claim.reviewer_notes:
        info.append(["Reviewer notes", claim.reviewer_notes])
    cell = styles["BodyText"]
    t = Table([[escape(str(a)), Paragraph(escape(str(b)), cell)] for a, b in info], colWidths=[45 * mm, 120 * mm])
    t.setStyle(TableStyle([("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                           ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey)]))
    from agent import safety

    advice = safety.evaluate(findings)
    story += [t, Spacer(1, 6 * mm), Paragraph("Summary", styles["Heading2"]),
              Paragraph(escape(claim.summary or ""), styles["BodyText"]),
              Paragraph(f"<b>Driving safety:</b> {escape(advice.headline)}. {escape(advice.reason)} "
                        "Full advice is in the separate <i>Safety and next steps</i> document.", styles["BodyText"]),
              Spacer(1, 4 * mm), Paragraph("Findings", styles["Heading2"])]

    if findings:
        photo_idx = {p.id: i + 1 for i, p in enumerate(photos)}
        rows = [["#", "Photo", "Part", "Damage", "Severity", "Source"]]
        for i, f in enumerate(findings, 1):
            if f.source == "reviewer":
                src = "Added by reviewer"
            elif f.source == "claimant":
                src = "Reported by policyholder"
            elif f.original:
                src = f"AI {f.confidence * 100:.0f}%, edited"
            else:
                src = f"AI {f.confidence * 100:.0f}%"
            rows.append([str(i), str(photo_idx.get(f.photo_id, "?")), pretty(f.part), pretty(f.damage_type),
                         f.severity.capitalize(), src])
        ft = Table(rows, repeatRows=1, colWidths=[10 * mm, 14 * mm, 45 * mm, 35 * mm, 22 * mm, 39 * mm])
        ft.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2b2f3a")),
                                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                                ("FONTSIZE", (0, 0), (-1, -1), 9)]))
        story.append(ft)
    else:
        story.append(Paragraph("No damage detected.", styles["BodyText"]))

    story += _guidelines(claim, styles)

    for i, p in enumerate(photos, 1):
        rel = p.annotated_path or p.path
        full = settings.DATA_DIR / rel
        if not p.quality_ok or not full.exists():
            continue
        img = cv2.imread(str(full))
        if img is None:
            continue
        h, w = img.shape[:2]
        max_w, max_h = 170 * mm, 110 * mm
        scale = min(max_w / w, max_h / h)
        story += [Spacer(1, 5 * mm), Paragraph(f"Photo {i}: {escape(p.original_name)}", styles["Heading4"]),
                  Image(str(full), width=w * scale, height=h * scale)]

    footer = ("Assessment generated automatically and reviewed by a claims adjuster."
              if claim.status in (STATUS_APPROVED, STATUS_REJECTED)
              else "Generated automatically. A claims adjuster must review and approve before use.")
    story += [Spacer(1, 8 * mm), Paragraph(f"<i>{footer}</i>", styles["BodyText"])]
    doc.build(story)
    return out_path


SEVERITY_GUIDE = [
    ("Minor", "Cosmetic damage such as light scratches or small dents. Usually repaired without replacing parts."),
    ("Moderate", "Damage that needs repair work on the part, for example panel beating, filling and painting."),
    ("Severe", "The part is likely to need replacing, and the damage may affect how safely the car can be driven."),
]


def _guidelines(claim: Claim, styles) -> list:
    """Plain-language guidance printed in every claim report."""
    from agent import safety
    from agent.safety_rules import DONTS

    body, bullet = styles["BodyText"], ParagraphStyle("gl", parent=styles["BodyText"], leftIndent=12, bulletIndent=2)
    out = [Spacer(1, 6 * mm), Paragraph("Guidelines for this claim", styles["Heading2"]),
           Paragraph("How to read this report", styles["Heading4"])]
    sev = Table([[Paragraph(f"<b>{a}</b>", body), Paragraph(escape(b), body)] for a, b in SEVERITY_GUIDE],
                colWidths=[25 * mm, 140 * mm])
    sev.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    checked = ("Every finding was checked by an adjuster before the decision was made."
               if claim.status in (STATUS_APPROVED, STATUS_REJECTED)
               else "This is a draft: an adjuster has not checked these findings yet.")
    out += [sev, Paragraph("Photo numbers in the findings table match the photos at the end of this report. "
                           f"Findings marked AI were detected automatically. {checked}", body)]
    out += [Paragraph("What happens next", styles["Heading4"])]
    out += [Paragraph(escape(t), bullet, bulletText=f"{i}.") for i, t in enumerate(safety.next_steps(claim), 1)]
    out += [Paragraph("Important", styles["Heading4"])]
    out += [Paragraph(escape(t), bullet, bulletText="•") for t in DONTS]
    out += [Paragraph("Contact", styles["Heading4"])]
    out += [Paragraph(f"{escape(a)}: <b>{escape(b)}</b>", bullet, bulletText="•") for a, b in safety.contact_lines()]
    out += [Paragraph(f"Quote claim number <b>CLM-{claim.id[:8].upper()}</b> when you contact us.", body)]
    return out

"""Sends the decision (approved / rejected) summary. Without SMTP settings, the email is written to data/outbox/."""
import logging
import smtplib
from email.message import EmailMessage

from config import settings
from db.models import STATUS_APPROVED, STATUS_REJECTED, Claim
from db.session import SessionLocal

log = logging.getLogger("agent.email")


def _build(claim: Claim) -> EmailMessage:
    msg = EmailMessage()
    approved = claim.status == STATUS_APPROVED
    msg["Subject"] = f"Your vehicle damage claim CLM-{claim.id[:8].upper()} has been {'approved' if approved else 'rejected'}"
    msg["From"] = settings.SMTP_FROM
    msg["To"] = claim.claimant_email
    lines = [
        f"Hello {claim.claimant_name or ''}".strip() + ",",
        "",
        "Your damage assessment has been reviewed and approved." if approved else
        "Your damage assessment has been reviewed and could not be approved.",
        "",
        f"Summary: {claim.summary or '-'}",
        f"Plate: {claim.plate_number or 'not read'}",
        f"VIN: {claim.vin or 'not read'}",
    ]
    if claim.reviewer_notes:
        lines += ["", f"{'Reviewer notes' if approved else 'Reason'}: {claim.reviewer_notes}"]
    lines += ["", "Attached: your damage report and a short Safety and next steps guide.",
              f"Claims helpline: {settings.CLAIMS_HELPLINE or 'see your policy documents'}"]
    msg.set_content("\n".join(lines))
    if claim.report_path:
        pdf = settings.DATA_DIR / claim.report_path
        if pdf.exists():
            msg.add_attachment(pdf.read_bytes(), maintype="application", subtype="pdf",
                               filename=f"damage-report-{claim.id}.pdf")
    try:
        from agent import safety

        if claim.photos:
            msg.add_attachment(safety.build_pdf(claim, safety.advice_for_claim(claim)), maintype="application",
                               subtype="pdf", filename=f"safety-next-steps-{claim.id[:8]}.pdf")
    except Exception:                       # the decision email matters more than the extra guide
        log.exception("Could not build the safety PDF for claim %s", claim.id)
    return msg


def send_decision_email(claim_id: str) -> None:
    """Runs as a queued job (see jobs.py) with its own DB session."""
    db = SessionLocal()
    try:
        claim = db.get(Claim, claim_id)
        if claim is None:
            return
        if claim.status not in (STATUS_APPROVED, STATUS_REJECTED):
            claim.email_status = "skipped"          # decision was undone / never made
            db.commit()
            return
        if not claim.claimant_email:
            claim.email_status = "skipped"
            db.commit()
            return
        try:
            msg = _build(claim)
            if not settings.SMTP_HOST:
                (settings.OUTBOX_DIR / f"{claim.id}.eml").write_bytes(bytes(msg))
                claim.email_status = "logged"
                log.info("SMTP not configured; email saved to outbox for claim %s", claim.id)
            else:
                if settings.SMTP_SSL:
                    smtp = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30)
                else:
                    smtp = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30)
                with smtp:
                    if not settings.SMTP_SSL:
                        smtp.starttls()
                    if settings.SMTP_USER:
                        smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                    smtp.send_message(msg)
                claim.email_status = "sent"
                log.info("approval email sent to %s for claim %s", claim.claimant_email, claim.id)
        except Exception:
            log.exception("sending email failed for claim %s", claim_id)
            claim.email_status = "failed"
        db.commit()
    finally:
        db.close()

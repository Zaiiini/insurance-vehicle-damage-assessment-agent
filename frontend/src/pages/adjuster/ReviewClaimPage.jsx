import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { reportUrl, resendEmail } from "../../api/client.js";
import AddPhotosPanel from "../../components/AddPhotosPanel.jsx";
import ApprovePanel from "../../components/ApprovePanel.jsx";
import DriveSafety from "../../components/DriveSafety.jsx";
import FindingsTable from "../../components/FindingsTable.jsx";
import ReportsReview from "../../components/ReportsReview.jsx";
import PhotoGallery from "../../components/PhotoGallery.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useClaim } from "../../hooks/useClaim.js";
import { claimNo, dateTime, pct } from "../../utils/format.js";

const EMAIL_TEXT = {
  pending: "Sending the decision email...",
  sent: "Decision emailed to the claimant.",
  logged: "Email saved on the server (SMTP is not configured, so nothing was sent).",
  skipped: "No email was sent.",
  failed: "The email could not be sent.",
};

function Identifiers({ claim }) {
  return (
    <dl className="ids">
      <div>
        <dt>Plate</dt>
        <dd>{claim.plate_number ? <span className="plate">{claim.plate_number}</span> : <span className="muted">Not read</span>}</dd>
      </div>
      <div>
        <dt>VIN</dt>
        <dd>{claim.vin ? <span className="vin">{claim.vin}</span> : <span className="muted">Not read</span>}</dd>
      </div>
      <div>
        <dt>Confidence</dt>
        <dd>{pct(claim.overall_confidence)}</dd>
      </div>
    </dl>
  );
}

function Decision({ claim, onUpdated }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const approved = claim.status === "approved";
  const canResend = claim.claimant_email && ["logged", "failed", "skipped"].includes(claim.email_status);

  const resend = async () => {
    setBusy(true);
    setError(null);
    try {
      onUpdated(await resendEmail(claim.id));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={`notice ${approved ? "notice-ok" : "notice-error"}`} role="status">
      <div>
        <strong>
          {approved ? "Approved" : "Rejected"} {dateTime(approved ? claim.approved_at : claim.rejected_at)}
          {claim.decided_by ? ` by ${claim.decided_by}` : ""}
        </strong>
        <p>{EMAIL_TEXT[claim.email_status] || ""}</p>
        {claim.reviewer_notes && (
          <p>
            {approved ? "Reviewer notes" : "Reason"}: {claim.reviewer_notes}
          </p>
        )}
        {canResend && (
          <div className="actions">
            <button type="button" className="btn btn-small" disabled={busy} onClick={resend}>
              {busy ? "Queueing..." : `Send email to ${claim.claimant_email}`}
            </button>
          </div>
        )}
        {error && <p role="alert">{error}</p>}
      </div>
    </div>
  );
}

export default function ReviewClaimPage() {
  const { claimId } = useParams();
  const { claim, setClaim, error, loading } = useClaim(claimId);

  if (loading) return <p className="muted" role="status">Loading claim...</p>;
  if (!claim) {
    return (
      <div className="empty">
        <h1>Claim not available</h1>
        <p>{error?.message || "Something went wrong."}</p>
        <Link to="/review">Back to the review queue</Link>
      </div>
    );
  }

  const closed = claim.status === "approved" || claim.status === "rejected";
  const reviewable = claim.status === "ready_for_review";

  return (
    <div>
      <p className="crumbs">
        <Link to="/review">Review queue</Link> / {claimNo(claim)}
      </p>
      <div className="page-head">
        <div>
          <h1>Claim {claimNo(claim)}</h1>
          <p className="muted">
            {claim.claimant_name || "Unnamed claimant"}
            {claim.claimant_email ? `, ${claim.claimant_email}` : ""}. Created {dateTime(claim.created_at)}.
          </p>
        </div>
        <StatusBadge status={claim.status} />
      </div>

      {error && (
        <p className="notice notice-error" role="alert">
          {error.message}
        </p>
      )}

      {claim.status === "processing" && (
        <div className="notice notice-info" role="status">
          <span className="spinner" aria-hidden="true" />
          <div>
            {claim.job_state === "queued" ? (
              <>
                <strong>Waiting for the analysis worker.</strong>
                <p>
                  The photos are queued. If this does not change within a minute, check that the worker is running
                  (<code>python worker.py</code> in the backend folder).
                </p>
              </>
            ) : (
              <>
                <strong>Analyzing your photos.</strong>
                <p>Checking photo quality, finding damage, matching it to car parts and reading the plate. This page updates on its own.</p>
              </>
            )}
          </div>
        </div>
      )}

      {claim.status === "needs_photos" && (
        <div className="notice notice-warn" role="alert">
          <div>
            <strong>More photos needed</strong>
            <p>{claim.message}</p>
            {claim.missing_items.length > 0 && (
              <ul>
                {claim.missing_items.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {claim.status === "failed" && (
        <div className="notice notice-error" role="alert">
          <div>
            <strong>The agent could not finish this claim</strong>
            <p>{claim.message}</p>
            <p>Adding photos runs the check again.</p>
          </div>
        </div>
      )}

      {closed && <Decision claim={claim} onUpdated={setClaim} />}

      {(reviewable || (closed && claim.summary)) && (
        <section className="card verdict" aria-labelledby="summary-title">
          <h2 id="summary-title" className="card-title">AI summary</h2>
          <p className="verdict-text">{claim.summary}</p>
          <Identifiers claim={claim} />
          {claim.message && reviewable && <p className="muted">{claim.message}</p>}
          {claim.report_url && (
            <div className="actions">
              <a className="btn" href={reportUrl(claim, { inline: true })} target="_blank" rel="noreferrer">
                {closed ? "View final report" : "View draft report"}
              </a>
              <a className="btn" href={reportUrl(claim)}>
                Download PDF
              </a>
            </div>
          )}
        </section>
      )}

      <DriveSafety claim={claim} compact />
      <ReportsReview claim={claim} editable={reviewable} onUpdated={setClaim} />

      {claim.findings.length > 0 || reviewable || closed ? (
        <section aria-labelledby="findings-title">
          <h2 id="findings-title">Findings</h2>
          {reviewable && (
            <p className="muted">Correct anything the AI got wrong: edit a finding, reject false detections or add damage it missed.</p>
          )}
          <FindingsTable findings={claim.findings} photos={claim.photos} editable={reviewable} claimId={claim.id} onUpdated={setClaim} />
        </section>
      ) : null}

      <section aria-labelledby="photos-title">
        <h2 id="photos-title">Photos ({claim.photos.length})</h2>
        <PhotoGallery photos={claim.photos} />
      </section>

      {(claim.status === "needs_photos" || claim.status === "failed") && (
        <AddPhotosPanel claim={claim} onUpdated={setClaim} />
      )}
      {(reviewable || claim.status === "needs_photos" || claim.status === "failed") && (
        <ApprovePanel key={claim.status} claim={claim} onUpdated={setClaim} />
      )}
    </div>
  );
}

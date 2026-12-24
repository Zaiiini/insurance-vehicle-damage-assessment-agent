import { Link, useParams } from "react-router-dom";
import { reportUrl } from "../../api/client.js";
import AddPhotosPanel from "../../components/AddPhotosPanel.jsx";
import ClaimantReports from "../../components/ClaimantReports.jsx";
import DriveSafety from "../../components/DriveSafety.jsx";
import PhotoGallery from "../../components/PhotoGallery.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useClaim } from "../../hooks/useClaim.js";
import { CLAIMANT_STATUS, claimNo, dateTime, titleCase } from "../../utils/format.js";

const STEPS = ["Submitted", "Photo check", "Adjuster review", "Decision"];

/** Index of the current step and whether it waits on the claimant. */
function progress(status) {
  switch (status) {
    case "processing":
      return { at: 1 };
    case "needs_photos":
    case "failed":
      return { at: 1, action: true };
    case "ready_for_review":
      return { at: 2 };
    case "approved":
    case "rejected":
      return { at: 4 };
    default:
      return { at: 0 };
  }
}

const partName = (p) => (p === "unidentified" ? "Part not identified" : titleCase(p));

/** Before the decision: what the photo check found, Part and Damage only. */
function Preliminary({ claim }) {
  return (
    <section className="card" aria-labelledby="prelim-title">
      <h2 id="prelim-title" className="card-title">What our photo check found</h2>
      <p className="muted">
        This is a preliminary automated assessment, not a decision. An adjuster checks it and decides how serious each
        item is.
      </p>
      {claim.findings.length > 0 ? (
        <div className="table-wrap">
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Part</th>
                <th scope="col">Damage</th>
              </tr>
            </thead>
            <tbody>
              {claim.findings.map((f) => (
                <tr key={f.id}>
                  <th scope="row">{partName(f.part)}</th>
                  <td>{titleCase(f.damage_type)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>We did not find visible damage in your photos.</p>
      )}
    </section>
  );
}

function Steps({ status }) {
  const { at, action } = progress(status);
  return (
    <ol className="steps" aria-label="Claim progress">
      {STEPS.map((s, i) => {
        const state = i < at ? "done" : i === at ? (action ? "action" : "current") : "todo";
        return (
          <li key={s} className={`step step-${state}`} aria-current={state === "current" || state === "action" ? "step" : undefined}>
            <span className="step-dot" aria-hidden="true">
              {state === "done" ? "✓" : i + 1}
            </span>
            <span className="step-label">{s}</span>
          </li>
        );
      })}
    </ol>
  );
}

export default function MyClaimPage() {
  const { claimId } = useParams();
  const { claim, setClaim, error, loading } = useClaim(claimId);

  if (loading) return <p className="muted" role="status">Loading claim...</p>;
  if (!claim) {
    return (
      <div className="empty">
        <h1>Claim not available</h1>
        <p>{error?.message || "Something went wrong."}</p>
        <Link to="/my/claims">Back to my claims</Link>
      </div>
    );
  }

  const decided = claim.status === "approved" || claim.status === "rejected";
  const needsPhotos = claim.status === "needs_photos" || claim.status === "failed";
  const underReview = claim.status === "ready_for_review" || claim.status === "needs_photos";

  return (
    <div className="narrow-wide">
      <p className="crumbs">
        <Link to="/my/claims">My claims</Link> / {claimNo(claim)}
      </p>
      <div className="page-head">
        <div>
          <h1>Claim {claimNo(claim)}</h1>
          <p className="muted">Filed {dateTime(claim.created_at)}</p>
        </div>
        <StatusBadge status={claim.status} audience="claimant" />
      </div>

      <section className="card">
        <Steps status={claim.status} />
        <p className="step-hint">{CLAIMANT_STATUS[claim.status]?.hint}</p>
        {claim.status === "processing" && (
          <p className="muted with-spinner">
            <span className="spinner" aria-hidden="true" /> This page updates on its own.
          </p>
        )}
      </section>

      {needsPhotos && (
        <div className="notice notice-warn" role="alert">
          <div>
            <strong>Please add more photos</strong>
            {claim.missing_items.length > 0 ? (
              <ul>
                {claim.missing_items.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
            ) : (
              <p>{claim.message}</p>
            )}
          </div>
        </div>
      )}
      {needsPhotos && <AddPhotosPanel claim={claim} onUpdated={setClaim} />}

      <DriveSafety claim={claim} />
      {underReview && <Preliminary claim={claim} />}
      {underReview && <ClaimantReports claim={claim} onUpdated={setClaim} canAdd />}

      {decided && (
        <section className={`card decision decision-${claim.status}`} aria-labelledby="decision-title">
          <h2 id="decision-title" className="card-title">
            {claim.status === "approved" ? "Your claim was approved" : "Your claim was not approved"}
          </h2>
          <p className="muted">
            Decided {dateTime(claim.status === "approved" ? claim.approved_at : claim.rejected_at)}
            {claim.decided_by ? ` by ${claim.decided_by}` : ""}.
          </p>
          {claim.reviewer_notes && (
            <p>
              <strong>{claim.status === "approved" ? "Adjuster notes: " : "Reason: "}</strong>
              {claim.reviewer_notes}
            </p>
          )}
          {claim.summary && <p>{claim.summary}</p>}
          {claim.findings.length > 0 && (
            <div className="table-wrap">
              <table className="ledger">
                <thead>
                  <tr>
                    <th scope="col">Part</th>
                    <th scope="col">Damage</th>
                    <th scope="col">Severity</th>
                  </tr>
                </thead>
                <tbody>
                  {claim.findings.map((f) => (
                    <tr key={f.id}>
                      <th scope="row">{partName(f.part)}</th>
                      <td>{titleCase(f.damage_type)}</td>
                      <td>
                        <span className={`severity severity-${f.severity}`}>{titleCase(f.severity)}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {claim.report_url && (
            <div className="actions">
              <a className="btn btn-primary" href={reportUrl(claim)}>
                Download report (PDF)
              </a>
              <a className="btn" href={reportUrl(claim, { inline: true })} target="_blank" rel="noreferrer">
                View in browser
              </a>
            </div>
          )}
        </section>
      )}
      {decided && <ClaimantReports claim={claim} onUpdated={setClaim} canAdd={false} />}

      <section aria-labelledby="photos-title">
        <h2 id="photos-title">Your photos ({claim.photos.length})</h2>
        <PhotoGallery photos={claim.photos} />
      </section>
    </div>
  );
}

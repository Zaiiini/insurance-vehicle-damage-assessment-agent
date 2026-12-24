import { useState } from "react";
import { reviewReport } from "../api/client.js";
import { dateTime, titleCase } from "../utils/format.js";

const SEVERITIES = ["minor", "moderate", "severe"];

function PendingReport({ claim, report, photoNo, editable, onUpdated }) {
  const [severity, setSeverity] = useState("");
  const [mode, setMode] = useState(null); // null | "dismiss"
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const send = async (review) => {
    setBusy(true);
    setError(null);
    try {
      onUpdated(await reviewReport(claim.id, report.id, review));
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  };

  return (
    <li className="report-row">
      <div>
        <strong>{titleCase(report.part)}</strong>: {titleCase(report.damage_type)}
        <p className="muted small">
          {photoNo ? `Photo ${photoNo}. ` : "No photo chosen. "}
          Reported {dateTime(report.created_at)}
          {report.note ? `. "${report.note}"` : ""}
        </p>
        {error && (
          <p className="notice notice-error" role="alert">
            {error}
          </p>
        )}
      </div>
      {editable && mode === null && (
        <div className="row-actions">
          <label className="sr-only" htmlFor={`sev-${report.id}`}>
            Severity
          </label>
          <select id={`sev-${report.id}`} value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">Severity</option>
            {SEVERITIES.map((s) => (
              <option key={s} value={s}>
                {titleCase(s)}
              </option>
            ))}
          </select>
          <button type="button" className="btn btn-primary btn-small" disabled={busy || !severity}
                  onClick={() => send({ action: "accept", severity })}>
            Accept
          </button>
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => setMode("dismiss")}>
            Dismiss
          </button>
        </div>
      )}
      {editable && mode === "dismiss" && (
        <div className="row-actions">
          <input aria-label="Reason (shown to the policyholder)" placeholder="Reason (shown to the policyholder)"
                 maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          <button type="button" className="btn btn-small" disabled={busy}
                  onClick={() => send({ action: "dismiss", note: note.trim() || null })}>
            Confirm dismiss
          </button>
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => setMode(null)}>
            Cancel
          </button>
        </div>
      )}
    </li>
  );
}

/** Adjuster: damage the policyholder says the AI missed. Accepting adds a finding. */
export default function ReportsReview({ claim, editable, onUpdated }) {
  if (claim.reports.length === 0) return null;
  const photoNo = Object.fromEntries(claim.photos.map((p, i) => [p.id, i + 1]));
  const pending = claim.reports.filter((r) => r.status === "pending");
  const done = claim.reports.filter((r) => r.status !== "pending");

  return (
    <section className="card" aria-labelledby="claimant-reports-title">
      <h2 id="claimant-reports-title" className="card-title">
        Reported by the policyholder {pending.length > 0 && <span className="count">{pending.length} to review</span>}
      </h2>
      {pending.length > 0 && editable && (
        <p className="muted">Accept to add it as a finding (choose the severity), or dismiss it with a reason. Approval is blocked until every report is handled.</p>
      )}
      {pending.length > 0 && !editable && (
        <p className="muted">These can be reviewed once the claim is ready for review.</p>
      )}
      <ul className="report-list">
        {pending.map((r) => (
          <PendingReport key={r.id} claim={claim} report={r} photoNo={photoNo[r.photo_id]} editable={editable} onUpdated={onUpdated} />
        ))}
        {done.map((r) => (
          <li key={r.id}>
            <div>
              <strong>{titleCase(r.part)}</strong>: {titleCase(r.damage_type)}
              {r.decision_note && <span className="muted"> ({r.decision_note})</span>}
            </div>
            <span className={`tag tag-${r.status}`}>{r.status === "accepted" ? "Accepted" : "Dismissed"}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

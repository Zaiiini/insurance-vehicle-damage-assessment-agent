import { useState } from "react";
import { approveClaim, rejectClaim } from "../api/client.js";

/** Reviewer decision: approve (only when the report is ready) or reject with a reason. */
export default function ApprovePanel({ claim, onUpdated }) {
  const hasEmail = Boolean(claim.claimant_email);
  const canApprove = claim.status === "ready_for_review";
  const pendingReports = (claim.reports || []).filter((r) => r.status === "pending").length;
  const [notes, setNotes] = useState("");
  const [sendEmail, setSendEmail] = useState(hasEmail);
  const [busy, setBusy] = useState(null); // "approve" | "reject" | null
  const [error, setError] = useState(null);

  const decide = async (action) => {
    setError(null);
    if (action === "reject" && !notes.trim()) {
      setError("Write the reason for rejecting in the notes field; it is sent to the claimant.");
      return;
    }
    setBusy(action);
    try {
      const opts = { sendEmail: hasEmail && sendEmail };
      onUpdated(
        action === "approve"
          ? await approveClaim(claim.id, { ...opts, reviewerNotes: notes.trim() })
          : await rejectClaim(claim.id, { ...opts, reason: notes.trim() }),
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <form
      className="panel"
      aria-labelledby="approve-title"
      onSubmit={(e) => {
        e.preventDefault();
        decide(canApprove ? "approve" : "reject");
      }}
    >
      <h2 id="approve-title">{canApprove ? "Review and decide" : "Reject this claim"}</h2>
      <p className="muted">
        {canApprove
          ? "Check the marked-up photos and correct the findings above if needed. Approving or rejecting closes the claim and finalizes the PDF."
          : "The agent could not finish this claim. You can still close it by rejecting it with a reason."}
      </p>
      <label className="field">
        <span>{canApprove ? "Notes (optional when approving, required when rejecting)" : "Reason (required)"}</span>
        <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} />
      </label>
      <label className="check">
        <input type="checkbox" checked={sendEmail} disabled={!hasEmail} onChange={(e) => setSendEmail(e.target.checked)} />
        <span>{hasEmail ? `Email the decision to ${claim.claimant_email}` : "No email address on this claim"}</span>
      </label>
      {canApprove && pendingReports > 0 && (
        <p className="muted">
          {pendingReports} damage report{pendingReports > 1 ? "s" : ""} from the policyholder still need{pendingReports > 1 ? "" : "s"} a decision before you can approve.
        </p>
      )}
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      <div className="actions">
        {canApprove && (
          <button type="submit" className="btn btn-primary" disabled={Boolean(busy) || pendingReports > 0}
                  title={pendingReports ? "Accept or dismiss the policyholder's reports first" : undefined}>
            {busy === "approve" ? "Approving..." : "Approve claim"}
          </button>
        )}
        <button type="button" className="btn" disabled={Boolean(busy)} onClick={() => decide("reject")}>
          {busy === "reject" ? "Rejecting..." : "Reject claim"}
        </button>
      </div>
    </form>
  );
}

import { CLAIMANT_STATUS, STATUS_LABELS } from "../utils/format.js";

/** Colored only where the status means something: amber = action needed, green = approved, red = rejected / failed. */
export default function StatusBadge({ status, audience = "staff" }) {
  const label = audience === "claimant" ? CLAIMANT_STATUS[status]?.label : STATUS_LABELS[status];
  // For the claimant, "failed" is something *they* can fix by adding photos, so it reads as action needed
  const tone = audience === "claimant" && status === "failed" ? "needs_photos" : status;
  return <span className={`badge badge-${tone}`}>{label || status}</span>;
}

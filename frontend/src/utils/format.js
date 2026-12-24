export const pct = (value) => (value == null ? "-" : `${Math.round(value * 100)}%`);

export const titleCase = (text) => {
  const s = String(text || "").replace(/[_-]+/g, " ").trim();
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : "-";
};

export const dateTime = (iso) => {
  if (!iso) return "-";
  // Backend timestamps are UTC; SQLite drops the zone, so add it back.
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
};

/** Short, readable claim reference shown to people (the full id stays in URLs). */
export const claimNo = (claim) => `CLM-${claim.id.slice(0, 8).toUpperCase()}`;

/** Status names for insurer staff. */
export const STATUS_LABELS = {
  created: "Created",
  processing: "Analyzing",
  needs_photos: "Needs photos",
  ready_for_review: "Ready for review",
  approved: "Approved",
  rejected: "Rejected",
  failed: "Failed",
};

/** Status names and explanations for policyholders. */
export const CLAIMANT_STATUS = {
  created: { label: "Submitted", hint: "We received your claim." },
  processing: { label: "Checking photos", hint: "We are checking your photos and assessing the damage." },
  needs_photos: { label: "Action needed", hint: "We need a few more photos from you." },
  ready_for_review: { label: "Under review", hint: "An insurance adjuster is reviewing your claim." },
  approved: { label: "Approved", hint: "Your claim was approved. The report is ready to download." },
  rejected: { label: "Not approved", hint: "Your claim was reviewed and could not be approved." },
  failed: { label: "Action needed", hint: "We could not process your photos. Please add new ones." },
};

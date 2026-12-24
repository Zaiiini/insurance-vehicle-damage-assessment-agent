// Thin wrapper over the FastAPI backend. All endpoints live here.
// Auth is an HttpOnly session cookie, so every request is sent with credentials.
// There are two portals with separate sessions (policyholder and insurance staff). Each request says which one it
// belongs to, so the same browser can be signed in to both, e.g. one tab per role.
export const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

/** "adjuster" on staff pages (/staff/..., /review/...), otherwise "claimant". */
export function portalForPath(pathname = window.location.pathname) {
  return pathname.startsWith("/review") || pathname.startsWith("/staff") ? "adjuster" : "claimant";
}

const withPortal = (url, portal = portalForPath()) => `${url}${url.includes("?") ? "&" : "?"}portal=${portal}`;

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

/** Backend returns media paths like /media/uploads/...; make them absolute. */
export function assetUrl(path) {
  if (!path) return null;
  // <img> cannot send headers, so the portal goes in the query string
  return /^https?:\/\//.test(path) ? path : withPortal(API_URL + path);
}

function detailToText(detail) {
  if (!detail) return null;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : "";
        return field && field !== "body" ? `${field}: ${d.msg}` : d.msg;
      })
      .join("; ");
  }
  return null;
}

async function request(path, options = {}, portal = portalForPath()) {
  let res;
  try {
    res = await fetch(API_URL + path, {
      credentials: "include",
      ...options,
      headers: { ...(options.headers || {}), "X-Portal": portal },
    });
  } catch {
    throw new ApiError(`Can't reach the server at ${API_URL}. Check that the backend is running.`, 0);
  }
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      message = detailToText((await res.json()).detail) || message;
    } catch {
      /* body was not JSON */
    }
    // Session expired or signed out elsewhere: let the auth context send the user to the sign-in page
    if (res.status === 401 && !path.startsWith("/auth/")) {
      window.dispatchEvent(new CustomEvent("auth:expired", { detail: { portal } }));
    }
    throw new ApiError(message, res.status);
  }
  return res;
}

const json = (method, body) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

// ---------------------------------------------------------------- auth

/** GET /auth/me -> the user signed in to that portal, or null */
export async function getMe(portal) {
  try {
    return await (await request("/auth/me", {}, portal)).json();
  } catch (e) {
    if (e.status === 401) return null;
    throw e;
  }
}

/** Sign in on one portal; the backend refuses an account whose role does not match it. */
export async function login(email, password, portal) {
  return (await request("/auth/login", json("POST", { email, password, portal }), portal)).json();
}

export async function register({ name, email, password }) {
  return (await request("/auth/register", json("POST", { name, email, password }), "claimant")).json();
}

/** Staff sign-up; needs the invite code from the administrator. */
export async function registerStaff({ name, email, password, inviteCode }) {
  return (
    await request("/auth/register/staff", json("POST", { name, email, password, invite_code: inviteCode }), "adjuster")
  ).json();
}

/** GET /auth/config -> { claimant_signup, staff_signup } */
export async function getAuthConfig() {
  return (await request("/auth/config")).json();
}

/** Signs out of one portal only. */
export async function logout(portal) {
  await request("/auth/logout", { method: "POST" }, portal);
}

// ---------------------------------------------------------------- claims

function photoForm(files) {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  return form;
}

/** POST /claims (claimant) */
export async function createClaim({ files, name, email }) {
  const form = photoForm(files);
  if (name) form.append("claimant_name", name);
  if (email) form.append("claimant_email", email);
  return (await request("/claims", { method: "POST", body: form })).json();
}

/** POST /claims/{id}/photos */
export async function addPhotos(claimId, files) {
  return (await request(`/claims/${claimId}/photos`, { method: "POST", body: photoForm(files) })).json();
}

/** GET /claims/{id} */
export async function getClaim(claimId) {
  return (await request(`/claims/${claimId}`)).json();
}

/** GET /claims  -> { items, total }  (adjuster: all claims, claimant: own claims) */
export async function listClaims({ status, q, limit = 20, offset = 0 } = {}) {
  const qs = new URLSearchParams({ limit, offset });
  if (status) qs.set("status", status);
  if (q) qs.set("q", q);
  const res = await request(`/claims?${qs}`);
  const items = await res.json();
  return { items, total: Number(res.headers.get("X-Total-Count") ?? items.length) };
}

/** GET /claims/stats (adjuster) -> { by_status, total } */
export async function getStats() {
  return (await request("/claims/stats")).json();
}

/** POST /claims/{id}/approve */
export async function approveClaim(claimId, { reviewerNotes, sendEmail }) {
  return (await request(`/claims/${claimId}/approve`, json("POST", { reviewer_notes: reviewerNotes || null, send_email: sendEmail }))).json();
}

/** POST /claims/{id}/reject */
export async function rejectClaim(claimId, { reason, sendEmail }) {
  return (await request(`/claims/${claimId}/reject`, json("POST", { reason, send_email: sendEmail }))).json();
}

/** PATCH /claims/{id}/findings/{findingId}  changes: {part?, damage_type?, severity?, rejected?} */
export async function updateFinding(claimId, findingId, changes) {
  return (await request(`/claims/${claimId}/findings/${findingId}`, json("PATCH", changes))).json();
}

/** POST /claims/{id}/findings  finding: {photo_id, part, damage_type, severity} */
export async function addFinding(claimId, finding) {
  return (await request(`/claims/${claimId}/findings`, json("POST", finding))).json();
}

let labelsPromise = null;
/** GET /meta/labels  (cached for the session) */
export function getLabels() {
  labelsPromise ??= request("/meta/labels")
    .then((r) => r.json())
    .catch((e) => {
      labelsPromise = null;
      throw e;
    });
  return labelsPromise;
}

/** POST /claims/{id}/email  (re-send the decision email) */
export async function resendEmail(claimId) {
  return (await request(`/claims/${claimId}/email`, { method: "POST" })).json();
}

/** GET /claims/{id}/report — `inline` opens it in the browser, otherwise the browser saves the PDF. */
export function reportUrl(claim, { inline = false } = {}) {
  if (!claim.report_url) return null;
  // v= changes after every edit so the browser never reuses an old copy
  const qs = new URLSearchParams({ v: claim.updated_at, portal: portalForPath() });
  if (inline) qs.set("inline", "true");
  return `${API_URL}${claim.report_url}?${qs}`;
}

/** GET /claims/{id}/safety — the "Safety & next steps" PDF (built fresh each time). */
export function safetyUrl(claim, { inline = false } = {}) {
  if (!claim.safety_url) return null;
  const qs = new URLSearchParams({ v: claim.updated_at, portal: portalForPath() });
  if (inline) qs.set("inline", "true");
  return `${API_URL}${claim.safety_url}?${qs}`;
}

/** POST /claims/{id}/reports  (policyholder: damage we missed)  report: {part, damage_type, note?, photo_id?} */
export async function addClaimantReport(claimId, report) {
  return (await request(`/claims/${claimId}/reports`, json("POST", report))).json();
}

/** POST /claims/{id}/reports/{reportId}/review  (adjuster)  {action: "accept"|"dismiss", severity?, note?} */
export async function reviewReport(claimId, reportId, review) {
  return (await request(`/claims/${claimId}/reports/${reportId}/review`, json("POST", review))).json();
}

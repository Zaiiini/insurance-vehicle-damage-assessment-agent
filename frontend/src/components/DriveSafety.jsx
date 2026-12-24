import { safetyUrl } from "../api/client.js";

// red / amber / green are used here only because they carry meaning: stop / care / ok
const TONE = { stop: "notice-error", care: "notice-warn", ok: "notice-ok" };

/** "Can I drive?" verdict from the fixed safety rules, plus the Safety & next steps PDF. */
export default function DriveSafety({ claim, compact = false }) {
  if (!claim.safety_url) return null;
  return (
    <section className={`notice ${TONE[claim.drive_verdict] || "notice-info"} drive`} aria-labelledby="drive-title">
      <div>
        <p className="drive-kicker" id="drive-title">
          Can I drive my car?
        </p>
        <strong className="drive-headline">{claim.drive_headline}</strong>
        {!compact && <p>{claim.drive_reason}</p>}
        <p className="drive-note">
          Based on your photos only. If you see warning lights, leaks or the steering pulls, stop and call for help.
        </p>
        <div className="actions">
          <a className="btn btn-small" href={safetyUrl(claim, { inline: true })} target="_blank" rel="noreferrer">
            Safety &amp; next steps (PDF)
          </a>
          <a className="btn btn-small" href={safetyUrl(claim)}>
            Download
          </a>
        </div>
      </div>
    </section>
  );
}

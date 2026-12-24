import { useEffect, useState } from "react";
import { addClaimantReport, getLabels } from "../api/client.js";
import { titleCase } from "../utils/format.js";

const STATUS_TEXT = {
  pending: "Waiting for the adjuster",
  accepted: "Added to your claim",
  dismissed: "Not added",
};

/** Damage the policyholder reported, and (while the claim is open) a form to report more. */
export default function ClaimantReports({ claim, onUpdated, canAdd }) {
  const [labels, setLabels] = useState(null);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ part: "", damage_type: "", note: "", photo_id: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (canAdd && open && !labels) getLabels().then(setLabels).catch((e) => setError(e.message));
  }, [canAdd, open, labels]);

  if (!canAdd && claim.reports.length === 0) return null;
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = { part: form.part, damage_type: form.damage_type };
      if (form.note.trim()) body.note = form.note.trim();
      if (form.photo_id) body.photo_id = form.photo_id;
      onUpdated(await addClaimantReport(claim.id, body));
      setForm({ part: "", damage_type: "", note: "", photo_id: "" });
      setOpen(false);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card" aria-labelledby="reports-title">
      <h2 id="reports-title" className="card-title">
        {canAdd ? "Did we miss something?" : "Damage you reported"}
      </h2>
      {canAdd && (
        <p className="muted">
          If you can see damage that is not in the list above, tell us. An adjuster checks every report before the
          decision.
        </p>
      )}

      {claim.reports.length > 0 && (
        <ul className="report-list">
          {claim.reports.map((r) => (
            <li key={r.id}>
              <div>
                <strong>{titleCase(r.part)}</strong>: {titleCase(r.damage_type)}
                {r.note && <span className="muted"> ({r.note})</span>}
                {r.status === "dismissed" && r.decision_note && (
                  <p className="muted small">Adjuster: {r.decision_note}</p>
                )}
              </div>
              <span className={`tag tag-${r.status}`}>{STATUS_TEXT[r.status] || r.status}</span>
            </li>
          ))}
        </ul>
      )}

      {canAdd && !open && (
        <div className="actions">
          <button type="button" className="btn" onClick={() => setOpen(true)}>
            Report missing damage
          </button>
        </div>
      )}

      {canAdd && open && (
        <form className="report-form" onSubmit={submit}>
          <label>
            Part of the car
            <select required value={form.part} onChange={set("part")}>
              <option value="">Choose a part</option>
              {labels?.parts
                .filter((p) => p !== "unidentified")
                .map((p) => (
                  <option key={p} value={p}>
                    {titleCase(p)}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Damage
            <select required value={form.damage_type} onChange={set("damage_type")}>
              <option value="">Choose the damage</option>
              {labels?.damage_types.map((d) => (
                <option key={d} value={d}>
                  {titleCase(d)}
                </option>
              ))}
            </select>
          </label>
          {claim.photos.length > 1 && (
            <label>
              Which photo shows it? <span className="muted">(optional)</span>
              <select value={form.photo_id} onChange={set("photo_id")}>
                <option value="">Not sure</option>
                {claim.photos.map((p, i) => (
                  <option key={p.id} value={p.id}>
                    Photo {i + 1}: {p.original_name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="span-all">
            Anything else? <span className="muted">(optional)</span>
            <textarea rows={2} maxLength={500} value={form.note} onChange={set("note")} placeholder="e.g. left side, near the wheel" />
          </label>
          {error && (
            <p className="notice notice-error span-all" role="alert">
              {error}
            </p>
          )}
          <div className="actions span-all">
            <button type="submit" className="btn btn-primary" disabled={busy || !labels}>
              {busy ? "Sending..." : "Send to adjuster"}
            </button>
            <button type="button" className="btn" onClick={() => setOpen(false)} disabled={busy}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

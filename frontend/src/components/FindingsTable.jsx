import { useEffect, useState } from "react";
import { addFinding, getLabels, updateFinding } from "../api/client.js";
import { pct, titleCase } from "../utils/format.js";

const SEVERITIES = ["minor", "moderate", "severe"];
const partName = (part) => (part === "unidentified" ? "Part not identified" : titleCase(part));

function Options({ values, current }) {
  // Keep the current value selectable even if it is not in the model's label list
  const all = current && !values.includes(current) ? [current, ...values] : values;
  return all.map((v) => (
    <option key={v} value={v}>
      {v === "unidentified" ? "Part not identified" : titleCase(v)}
    </option>
  ));
}

function sourceTag(f) {
  if (f.source === "reviewer") return <span className="tag">Added by reviewer</span>;
  if (f.source === "claimant") return <span className="tag">Reported by policyholder</span>;
  if (f.original) {
    const was = [partName(f.original.part), titleCase(f.original.damage_type), titleCase(f.original.severity)].join(", ");
    return (
      <span className="tag" title={`AI said: ${was}`}>
        Edited
      </span>
    );
  }
  return null;
}

function FindingRow({ f, photoNumber, editable, labels, onSave }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(f);
  const [busy, setBusy] = useState(false);

  const save = async (changes) => {
    setBusy(true);
    try {
      await onSave(f.id, changes);
      setEditing(false);
    } finally {
      setBusy(false);
    }
  };

  if (editing) {
    return (
      <tr>
        <th scope="row">
          <select aria-label="Part" value={draft.part} onChange={(e) => setDraft({ ...draft, part: e.target.value })}>
            <Options values={labels.parts} current={draft.part} />
          </select>
        </th>
        <td>
          <select aria-label="Damage type" value={draft.damage_type} onChange={(e) => setDraft({ ...draft, damage_type: e.target.value })}>
            <Options values={labels.damage_types} current={draft.damage_type} />
          </select>
        </td>
        <td>
          <select aria-label="Severity" value={draft.severity} onChange={(e) => setDraft({ ...draft, severity: e.target.value })}>
            <Options values={SEVERITIES} current={draft.severity} />
          </select>
        </td>
        <td className="num">{f.source !== "model" ? "-" : pct(f.confidence)}</td>
        <td className="num">{photoNumber}</td>
        <td className="row-actions">
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            onClick={() => save({ part: draft.part, damage_type: draft.damage_type, severity: draft.severity })}
          >
            Save
          </button>
          <button type="button" className="btn" disabled={busy} onClick={() => setEditing(false)}>
            Cancel
          </button>
        </td>
      </tr>
    );
  }

  return (
    <tr className={f.rejected ? "is-rejected" : undefined}>
      <th scope="row">
        {partName(f.part)}
        {sourceTag(f)}
        {f.rejected && <span className="tag tag-rejected">Rejected</span>}
      </th>
      <td>{titleCase(f.damage_type)}</td>
      <td>
        <span className={`severity severity-${f.severity}`}>{titleCase(f.severity)}</span>
      </td>
      <td className="num">{f.source !== "model" ? "-" : pct(f.confidence)}</td>
      <td className="num">{photoNumber}</td>
      {editable && (
        <td className="row-actions">
          {!f.rejected && (
            <button
              type="button"
              className="btn"
              disabled={busy || !labels}
              onClick={() => {
                setDraft(f);
                setEditing(true);
              }}
            >
              Edit
            </button>
          )}
          <button type="button" className="btn" disabled={busy} onClick={() => save({ rejected: !f.rejected })}>
            {f.rejected ? "Restore" : "Reject"}
          </button>
        </td>
      )}
    </tr>
  );
}

function AddFindingForm({ claimId, photos, labels, onUpdated }) {
  const usable = photos.filter((p) => p.quality_ok !== false);
  const empty = { photo_id: usable[0]?.id || "", part: labels.parts[0], damage_type: labels.damage_types[0], severity: "minor" };
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(empty);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const number = Object.fromEntries(photos.map((p, i) => [p.id, i + 1]));

  if (!open) {
    return (
      <div className="actions">
        <button type="button" className="btn" onClick={() => (setDraft(empty), setOpen(true))} disabled={!usable.length}>
          Add missed damage
        </button>
      </div>
    );
  }

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      onUpdated(await addFinding(claimId, draft));
      setOpen(false);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const set = (k) => (e) => setDraft({ ...draft, [k]: e.target.value });
  return (
    <div>
      <div className="add-finding">
        <label className="field">
          <span>Photo</span>
          <select value={draft.photo_id} onChange={set("photo_id")}>
            {usable.map((p) => (
              <option key={p.id} value={p.id}>
                Photo {number[p.id]}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Part</span>
          <select value={draft.part} onChange={set("part")}>
            <Options values={labels.parts} />
          </select>
        </label>
        <label className="field">
          <span>Damage</span>
          <select value={draft.damage_type} onChange={set("damage_type")}>
            <Options values={labels.damage_types} />
          </select>
        </label>
        <label className="field">
          <span>Severity</span>
          <select value={draft.severity} onChange={set("severity")}>
            <Options values={SEVERITIES} />
          </select>
        </label>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={submit}>
          {busy ? "Adding..." : "Add finding"}
        </button>
        <button type="button" className="btn" disabled={busy} onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

/**
 * Findings ledger. With `editable` (claim is ready for review) the reviewer can correct, reject / restore
 * findings and add damage the model missed; every change returns the updated claim via onUpdated.
 */
export default function FindingsTable({ findings, photos, editable = false, claimId, onUpdated }) {
  const [labels, setLabels] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (editable) getLabels().then(setLabels, (e) => setError(e.message));
  }, [editable]);

  const save = async (findingId, changes) => {
    setError(null);
    try {
      onUpdated(await updateFinding(claimId, findingId, changes));
    } catch (e) {
      setError(e.message);
      throw e;
    }
  };

  const photoNumber = Object.fromEntries(photos.map((p, i) => [p.id, i + 1]));
  return (
    <>
      {findings.length === 0 ? (
        <p className="muted">No visible damage was detected in the usable photos.</p>
      ) : (
        <div className="table-wrap">
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Part</th>
                <th scope="col">Damage</th>
                <th scope="col">Severity</th>
                <th scope="col" className="num">
                  Confidence
                </th>
                <th scope="col" className="num">
                  Photo
                </th>
                {editable && (
                  <th scope="col" className="row-actions">
                    <span className="sr-only">Review</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {findings.map((f) => (
                <FindingRow
                  key={f.id}
                  f={f}
                  photoNumber={photoNumber[f.photo_id] ?? "-"}
                  editable={editable}
                  labels={labels}
                  onSave={save}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {editable && labels && <AddFindingForm claimId={claimId} photos={photos} labels={labels} onUpdated={onUpdated} />}
    </>
  );
}

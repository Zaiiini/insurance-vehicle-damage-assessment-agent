import { useState } from "react";
import { addPhotos } from "../api/client.js";
import PhotoDropzone from "./PhotoDropzone.jsx";

/** The "Ask for photos" loop: upload more photos and re-run the agent. */
export default function AddPhotosPanel({ claim, onUpdated }) {
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      onUpdated(await addPhotos(claim.id, files));
      setFiles([]);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel" aria-labelledby="add-photos-title">
      <h2 id="add-photos-title">Add more photos</h2>
      <PhotoDropzone files={files} onChange={setFiles} existingCount={claim.photo_count} disabled={busy} />
      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      <div className="actions">
        <button type="button" className="btn btn-primary" disabled={!files.length || busy} onClick={submit}>
          {busy ? "Uploading..." : `Upload ${files.length || ""} photo${files.length === 1 ? "" : "s"} and re-check`}
        </button>
      </div>
    </section>
  );
}

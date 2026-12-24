import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { createClaim } from "../../api/client.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import PhotoDropzone from "../../components/PhotoDropzone.jsx";

const CHECKLIST = [
  "Whole car from the front and the back",
  "Each side of the car",
  "Close-ups of every damaged area",
  "Licence plate, and the VIN plate if you can reach it",
];

export default function NewClaimPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [files, setFiles] = useState([]);
  const [email, setEmail] = useState(user.email);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const claim = await createClaim({ files, email: email.trim() });
      navigate(`/my/claims/${claim.id}`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <form className="narrow" onSubmit={submit}>
      <h1>Report vehicle damage</h1>
      <p className="lead">
        Upload photos of your vehicle. We check the photos, assess the damage and an insurance adjuster reviews the
        result. You will get the decision by email.
      </p>

      <section className="card">
        <h2 className="card-title">Photos to take</h2>
        <ul className="checklist">
          {CHECKLIST.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
        <PhotoDropzone files={files} onChange={setFiles} disabled={busy} />
      </section>

      <section className="card">
        <h2 className="card-title">Contact</h2>
        <label className="field">
          <span>Send the decision to</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
        </label>
      </section>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}

      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={!files.length || busy}>
          {busy ? "Uploading..." : `Submit claim with ${files.length || "no"} photo${files.length === 1 ? "" : "s"}`}
        </button>
      </div>
    </form>
  );
}

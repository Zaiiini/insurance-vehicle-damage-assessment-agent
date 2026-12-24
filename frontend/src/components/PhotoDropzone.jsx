import { useEffect, useRef, useState } from "react";

const MAX_MB = 15; // matches backend MAX_UPLOAD_MB
const MAX_FILES = 20; // matches backend MAX_PHOTOS_PER_CLAIM
const EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp", ".bmp"];

const sameFile = (a, b) => a.name === b.name && a.size === b.size && a.lastModified === b.lastModified;

/** Drag-and-drop photo picker. `files` is controlled by the parent. */
export default function PhotoDropzone({ files, onChange, existingCount = 0, disabled = false }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [problems, setProblems] = useState([]);
  const [previews, setPreviews] = useState([]);

  useEffect(() => {
    const next = files.map((file) => ({ file, url: URL.createObjectURL(file) }));
    setPreviews(next);
    return () => next.forEach((p) => URL.revokeObjectURL(p.url));
  }, [files]);

  const addFiles = (incoming) => {
    const issues = [];
    const accepted = [...files];
    for (const file of Array.from(incoming)) {
      const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
      if (!EXTENSIONS.includes(ext)) issues.push(`${file.name}: use a JPG, PNG, WebP or BMP image.`);
      else if (file.size > MAX_MB * 1024 * 1024) issues.push(`${file.name}: larger than ${MAX_MB} MB.`);
      else if (accepted.some((f) => sameFile(f, file))) continue;
      else if (existingCount + accepted.length >= MAX_FILES) {
        issues.push(`A claim can have at most ${MAX_FILES} photos.`);
        break;
      } else accepted.push(file);
    }
    setProblems(issues);
    onChange(accepted);
  };

  const remove = (index) => onChange(files.filter((_, i) => i !== index));

  return (
    <div>
      <div
        className={`dropzone${dragging ? " is-dragging" : ""}${disabled ? " is-disabled" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (!disabled) addFiles(e.dataTransfer.files);
        }}
      >
        <p className="dropzone-title">Drop accident photos here</p>
        <p className="muted">
          Include wide shots of the whole car and close-ups of each damaged area. If visible, add the licence plate and
          the VIN plate.
        </p>
        <button type="button" className="btn" disabled={disabled} onClick={() => inputRef.current?.click()}>
          Choose photos
        </button>
        <input
          ref={inputRef}
          type="file"
          accept="image/*"
          multiple
          hidden
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = "";
          }}
        />
      </div>

      {problems.length > 0 && (
        <ul className="notice notice-error" role="alert">
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}

      {previews.length > 0 && (
        <ul className="previews" aria-label="Selected photos">
          {previews.map((p, i) => (
            <li key={`${p.file.name}-${p.file.size}-${p.file.lastModified}`}>
              <img src={p.url} alt={p.file.name} />
              <button type="button" className="remove" onClick={() => remove(i)} aria-label={`Remove ${p.file.name}`}>
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

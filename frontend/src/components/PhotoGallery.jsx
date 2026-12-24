import { assetUrl } from "../api/client.js";

/** Shows the annotated photo when the agent has made one, otherwise the original. */
export default function PhotoGallery({ photos }) {
  if (!photos.length) return null;
  return (
    <ul className="gallery">
      {photos.map((p, i) => {
        const src = assetUrl(p.annotated_url || p.url);
        return (
          <li key={p.id}>
            <a href={src} target="_blank" rel="noreferrer">
              <img src={src} alt={`Photo ${i + 1}: ${p.original_name}`} loading="lazy" />
            </a>
            <p className="caption">
              <strong>Photo {i + 1}</strong> {p.original_name}
            </p>
            {p.quality_ok === false && (
              <ul className="quality-notes">
                {(p.quality_notes || []).map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            )}
          </li>
        );
      })}
    </ul>
  );
}

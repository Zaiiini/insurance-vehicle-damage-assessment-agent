import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { listClaims } from "../../api/client.js";
import StatusBadge from "../../components/StatusBadge.jsx";
import { CLAIMANT_STATUS, claimNo, dateTime } from "../../utils/format.js";

export default function MyClaimsPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    listClaims({ limit: 100 }).then(setData, (e) => setError(e.message));
  }, []);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>My claims</h1>
          <p className="muted">Follow your claims and download the report once a decision is made.</p>
        </div>
        <Link className="btn btn-primary" to="/my/claims/new">
          Report damage
        </Link>
      </div>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}
      {!data && !error && <p className="muted" role="status">Loading...</p>}

      {data && data.items.length === 0 && (
        <div className="card empty">
          <h2>No claims yet</h2>
          <p>Had an accident? Report it with a few photos and we take it from there.</p>
          <Link className="btn btn-primary" to="/my/claims/new">
            Report damage
          </Link>
        </div>
      )}

      {data && data.items.length > 0 && (
        <ul className="claim-cards">
          {data.items.map((c) => (
            <li key={c.id}>
              <Link className="card claim-card" to={`/my/claims/${c.id}`}>
                <div className="claim-card-head">
                  <strong>{claimNo(c)}</strong>
                  <StatusBadge status={c.status} audience="claimant" />
                </div>
                <p className="muted">{CLAIMANT_STATUS[c.status]?.hint}</p>
                <p className="claim-card-meta">
                  Filed {dateTime(c.created_at)} · {c.photo_count} photo{c.photo_count === 1 ? "" : "s"}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

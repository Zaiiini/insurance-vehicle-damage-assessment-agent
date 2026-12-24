import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getStats, listClaims } from "../../api/client.js";
import StatusBadge from "../../components/StatusBadge.jsx";
import { claimNo, dateTime, pct, STATUS_LABELS } from "../../utils/format.js";

const PAGE_SIZE = 20;
// The adjuster's work comes first
const TILES = [
  { status: "ready_for_review", label: "Ready for review" },
  { status: "needs_photos", label: "Waiting for photos" },
  { status: "processing", label: "Analyzing" },
  { status: "approved", label: "Approved" },
  { status: "rejected", label: "Rejected" },
];

export default function QueuePage() {
  // Filters live in the URL so "Back" from a claim returns to the same view
  const [params, setParams] = useSearchParams({ status: "ready_for_review" });
  const status = params.get("status") || "";
  const q = params.get("q") || "";
  const offset = Number(params.get("offset") || 0);
  const [search, setSearch] = useState(q);
  const [data, setData] = useState({ items: [], total: 0 });
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const update = (changes) => {
    const next = { status, q, offset: 0, ...changes };
    setParams(Object.fromEntries(Object.entries(next).filter(([, v]) => v !== "" && v !== 0)));
  };

  useEffect(() => {
    getStats().then(setStats, () => setStats(null));
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    listClaims({ status: status || undefined, q: q || undefined, limit: PAGE_SIZE, offset })
      .then((d) => !cancelled && (setData(d), setError(null)))
      .catch((e) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [status, q, offset]);

  const from = data.total ? offset + 1 : 0;
  const to = Math.min(offset + PAGE_SIZE, data.total);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Review queue</h1>
          <p className="muted">
            {stats ? `${stats.total} claim${stats.total === 1 ? "" : "s"} in total.` : "\u00a0"}
          </p>
        </div>
      </div>

      <div className="tiles" role="group" aria-label="Filter by status">
        {TILES.map((t) => (
          <button
            key={t.status}
            type="button"
            className={`tile${status === t.status ? " is-active" : ""}`}
            aria-pressed={status === t.status}
            onClick={() => update({ status: status === t.status ? "" : t.status })}
          >
            <span className="tile-value">{stats ? stats.by_status[t.status] || 0 : "–"}</span>
            <span className="tile-label">{t.label}</span>
          </button>
        ))}
      </div>

      <form
        className="toolbar"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          update({ q: search.trim() });
        }}
      >
        <input
          type="search"
          placeholder="Search claim number, claimant, email or plate"
          aria-label="Search claims"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select aria-label="Status" value={status} onChange={(e) => update({ status: e.target.value })}>
          <option value="">All statuses</option>
          {Object.entries(STATUS_LABELS)
            .filter(([v]) => v !== "created")
            .map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
        </select>
        <button type="submit" className="btn">
          Search
        </button>
      </form>

      {error && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}

      {!loading && !error && data.items.length === 0 ? (
        <div className="card empty">
          <p>{status === "ready_for_review" && !q ? "Nothing waiting for review. Nice work." : "No claims match these filters."}</p>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Claim</th>
                <th scope="col">Status</th>
                <th scope="col">Claimant</th>
                <th scope="col">Plate</th>
                <th scope="col" className="num">
                  Findings
                </th>
                <th scope="col" className="num">
                  AI confidence
                </th>
                <th scope="col">Filed</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id}>
                  <th scope="row">
                    <Link to={`/review/claims/${c.id}`}>{claimNo(c)}</Link>
                  </th>
                  <td>
                    <StatusBadge status={c.status} />
                  </td>
                  <td>
                    {c.claimant_name || "-"}
                    {c.claimant_email && <div className="cell-sub">{c.claimant_email}</div>}
                  </td>
                  <td>{c.plate_number || "-"}</td>
                  <td className="num">{c.finding_count}</td>
                  <td className="num">{pct(c.overall_confidence)}</td>
                  <td>{dateTime(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data.total > 0 && (
        <div className="pager">
          <span className="muted">
            {from}-{to} of {data.total}
          </span>
          <button type="button" className="btn btn-small" disabled={offset === 0} onClick={() => update({ offset: Math.max(0, offset - PAGE_SIZE) })}>
            Previous
          </button>
          <button type="button" className="btn btn-small" disabled={to >= data.total} onClick={() => update({ offset: offset + PAGE_SIZE })}>
            Next
          </button>
        </div>
      )}
    </div>
  );
}

import { Link } from "react-router-dom";

/*
 * Split-screen frame for the sign-in and sign-up pages.
 * Left: the product's signature, a real damaged car with the detections drawn on it, the way the review
 * screen shows them. The photo and the boxes share one SVG coordinate system (the photo's own pixels,
 * 4240 x 2832), so the boxes stay on the damage at every screen size; "slice" crops like background-size: cover.
 * Right: the form on a calm, solid background.
 */

const PHOTO = { src: "/login-car-web.jpg", w: 4240, h: 2832 };
// Frame on the damaged front and lift the car up, so the boxes sit above the text at the bottom.
// The view runs past the photo's bottom edge; the shade fades the photo into solid dark before it ends.
const VIEW = { x: 740, y: 420, w: 3480, h: 2832 };

// severity colours carry meaning (severe = red, moderate = amber), as everywhere else in the app
const DETECTIONS = [
  { label: "Front bumper · Severe", conf: "94%", tone: "severe", x: 1830, y: 1080, w: 1810, h: 1000, tag: "below" },
  { label: "Headlight · Moderate", conf: "88%", tone: "moderate", x: 1330, y: 950, w: 940, h: 330, tag: "above" },
];

const COPY = {
  claimant: {
    kicker: "For policyholders",
    title: "Photos in. Damage found. A person decides.",
    points: ["Damage and parts detected from your photos", "Safety advice straight away", "Every claim reviewed by an adjuster"],
  },
  adjuster: {
    kicker: "For insurance staff",
    title: "Every claim arrives already assessed.",
    points: ["Damage, parts, plate and VIN pre-filled", "Correct, accept or reject each finding", "Final report and email on approval"],
  },
};

function DamagePhoto() {
  return (
    <svg className="auth-photo" viewBox={`${VIEW.x} ${VIEW.y} ${VIEW.w} ${VIEW.h}`} preserveAspectRatio="xMidYMid slice"
         aria-hidden="true" focusable="false">
      <defs>
        {/* stops are fractions of the view height; the photo ends at (PHOTO.h - VIEW.y) / VIEW.h = 0.85 */}
        <linearGradient id="auth-shade" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0b0d14" stopOpacity="0.6" />
          <stop offset="0.3" stopColor="#0b0d14" stopOpacity="0.3" />
          <stop offset="0.55" stopColor="#0b0d14" stopOpacity="0.45" />
          <stop offset="0.8" stopColor="#0b0d14" stopOpacity="1" />
        </linearGradient>
      </defs>
      <rect x={VIEW.x - 2000} y={VIEW.y} width={VIEW.w + 4000} height={VIEW.h} fill="#0b0d14" />
      <image href={PHOTO.src} x="0" y="0" width={PHOTO.w} height={PHOTO.h} />
      <rect x={VIEW.x - 2000} y={VIEW.y} width={VIEW.w + 4000} height={VIEW.h} fill="url(#auth-shade)" />
      {DETECTIONS.map((d) => {
        const tagW = d.label.length * 27 + 170;
        const tagY = d.tag === "below" ? d.y + d.h + 16 : d.y - 100;
        return (
          <g key={d.label} className={`det det-${d.tone}`}>
            <rect className="det-fill" x={d.x} y={d.y} width={d.w} height={d.h} rx="14" />
            <rect className="det-line" x={d.x} y={d.y} width={d.w} height={d.h} rx="14" />
            <g transform={`translate(${d.x} ${tagY})`}>
              <rect className="det-tag" width={tagW} height="84" rx="12" />
              <text x="28" y="56">
                {d.label}
                <tspan className="det-conf" dx="22">
                  {d.conf}
                </tspan>
              </text>
            </g>
          </g>
        );
      })}
    </svg>
  );
}

export default function AuthShell({ portal = "claimant", children }) {
  const c = COPY[portal] || COPY.claimant;
  return (
    <div className="auth-shell">
      <aside className="auth-visual">
        <DamagePhoto />
        <div className="auth-visual-content">
          <Link to="/" className="auth-brand">
            <span className="brand-mark" aria-hidden="true" />
            Damage assessment
          </Link>
          <div className="auth-pitch">
            <p className="auth-kicker">{c.kicker}</p>
            <p className="auth-title">{c.title}</p>
            <ul>
              {c.points.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          </div>
        </div>
      </aside>
      <main className="auth-side">
        <Link to="/" className="auth-brand auth-brand-mobile">
          <span className="brand-mark" aria-hidden="true" />
          Damage assessment
        </Link>
        {children}
      </main>
    </div>
  );
}

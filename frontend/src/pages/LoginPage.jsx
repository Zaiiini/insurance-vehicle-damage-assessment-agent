import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { PORTALS, useAuth } from "../auth/AuthContext.jsx";
import AuthShell from "../components/AuthShell.jsx";

const TEXT = {
  claimant: {
    title: "Policyholder sign in",
    intro: "Report damage to your vehicle and follow your claims.",
  },
  adjuster: {
    title: "Insurance staff sign in",
    intro: "Review claims, correct findings and make decisions.",
  },
};

/** One sign-in page per portal. The backend refuses accounts of the other role. */
export default function LoginPage({ portal }) {
  const { users, signup, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const p = PORTALS[portal];

  if (users[portal]) return <Navigate to={p.home} replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(portal, email.trim(), password);
      const from = location.state?.from;
      navigate(from && from.startsWith(p.home.split("/").slice(0, 2).join("/")) ? from : p.home, { replace: true });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  const other = portal === "claimant" ? "adjuster" : "claimant";
  return (
    <AuthShell portal={portal}>
      <form className="auth-card" onSubmit={submit}>
        <p className={`portal-tag portal-${portal}`}>{p.name}</p>
        <h1>{TEXT[portal].title}</h1>
        <p className="muted">{TEXT[portal].intro}</p>
        <label className="field">
          <span>Email</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required autoFocus />
        </label>
        <label className="field">
          <span>Password</span>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </label>
        {error && (
          <p className="notice notice-error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
            {busy ? "Signing in..." : "Sign in"}
          </button>
        </div>
        {portal === "claimant" && signup.claimant_signup && (
          <p className="auth-switch">
            New policyholder? <Link to={p.register}>Create an account</Link>
          </p>
        )}
        {portal === "adjuster" && (
          <p className="auth-switch">
            {signup.staff_signup ? (
              <>
                New staff member? <Link to={p.register}>Create a staff account</Link>
              </>
            ) : (
              "New staff member? Ask your administrator for an account."
            )}
          </p>
        )}
        <p className="auth-switch">
          {portal === "claimant" ? "Insurance staff? " : "Policyholder? "}
          <Link to={PORTALS[other].login}>Sign in here</Link>
        </p>
      </form>
    </AuthShell>
  );
}

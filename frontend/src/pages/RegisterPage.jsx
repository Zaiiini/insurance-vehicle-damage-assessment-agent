import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { PORTALS, useAuth } from "../auth/AuthContext.jsx";
import AuthShell from "../components/AuthShell.jsx";

const TEXT = {
  claimant: {
    title: "Create your account",
    intro: "For policyholders reporting damage to their vehicle.",
    next: "/my/claims/new",
  },
  adjuster: {
    title: "Create a staff account",
    intro: "For insurance staff who review claims. You need the staff invite code from your administrator.",
    next: "/review",
  },
};

/** Sign-up for one portal. Staff sign-up also needs the invite code (checked by the backend). */
export default function RegisterPage({ portal }) {
  const { users, signup, register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "", confirm: "", inviteCode: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const p = PORTALS[portal];
  const staff = portal === "adjuster";

  if (users[portal]) return <Navigate to={p.home} replace />;

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    if (form.password !== form.confirm) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await register(portal, {
        name: form.name.trim(),
        email: form.email.trim(),
        password: form.password,
        inviteCode: form.inviteCode.trim(),
      });
      navigate(TEXT[portal].next, { replace: true });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  const closed = staff ? !signup.staff_signup : !signup.claimant_signup;

  return (
    <AuthShell portal={portal}>
      <form className="auth-card" onSubmit={submit}>
        <p className={`portal-tag portal-${portal}`}>{p.name}</p>
        <h1>{TEXT[portal].title}</h1>
        <p className="muted">{TEXT[portal].intro}</p>

        {closed ? (
          <p className="notice notice-warn">
            {staff
              ? "Staff sign-up is switched off. Ask your administrator to create your account."
              : "Sign-up is currently closed."}
          </p>
        ) : (
          <>
            <label className="field">
              <span>Full name</span>
              <input type="text" value={form.name} onChange={set("name")} autoComplete="name" required maxLength={200} autoFocus />
            </label>
            <label className="field">
              <span>{staff ? "Work email" : "Email"}</span>
              <input type="email" value={form.email} onChange={set("email")} autoComplete="email" required />
            </label>
            <label className="field">
              <span>Password</span>
              <input type="password" value={form.password} onChange={set("password")} autoComplete="new-password" minLength={8} required />
              <small className="muted">At least 8 characters.</small>
            </label>
            <label className="field">
              <span>Repeat password</span>
              <input type="password" value={form.confirm} onChange={set("confirm")} autoComplete="new-password" required />
            </label>
            {staff && (
              <label className="field">
                <span>Staff invite code</span>
                <input type="password" value={form.inviteCode} onChange={set("inviteCode")} autoComplete="off" required />
                <small className="muted">Given to you by your administrator.</small>
              </label>
            )}
            {error && (
              <p className="notice notice-error" role="alert">
                {error}
              </p>
            )}
            <div className="actions">
              <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
                {busy ? "Creating account..." : staff ? "Create staff account" : "Create account"}
              </button>
            </div>
          </>
        )}

        <p className="auth-switch">
          Already have an account? <Link to={p.login}>Sign in</Link>
        </p>
        <p className="auth-switch">
          {staff ? "Policyholder? " : "Insurance staff? "}
          <Link to={staff ? PORTALS.claimant.login : PORTALS.adjuster.login}>{staff ? "Policyholder sign in" : "Staff sign in"}</Link>
        </p>
      </form>
    </AuthShell>
  );
}

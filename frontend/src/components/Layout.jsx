import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { PORTALS, useAuth } from "../auth/AuthContext.jsx";

const NAV = {
  claimant: [
    { to: "/my/claims", label: "My claims", end: true },
    { to: "/my/claims/new", label: "Report damage" },
  ],
  adjuster: [{ to: "/review", label: "Review queue" }],
};

export default function Layout() {
  const { user, portal, logout } = useAuth();
  const navigate = useNavigate();

  const signOut = async () => {
    await logout(portal);
    navigate(PORTALS[portal].login, { replace: true });
  };

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <NavLink to={user ? PORTALS[portal].home : "/"} className="brand">
            <span className="brand-mark" aria-hidden="true" />
            Damage assessment
            {portal === "adjuster" && <span className="brand-sub">Staff</span>}
          </NavLink>
          {user && (
            <nav aria-label="Main">
              {(NAV[user.role] || []).map((n) => (
                <NavLink key={n.to} to={n.to} end={n.end}>
                  {n.label}
                </NavLink>
              ))}
            </nav>
          )}
          {user && (
            <div className="user-menu">
              <span className="user-name" title={`${user.email} (${PORTALS[portal].name.toLowerCase()})`}>
                {user.name}
              </span>
              <button type="button" className="btn btn-ghost btn-small" onClick={signOut}>
                Sign out
              </button>
            </div>
          )}
        </div>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  );
}

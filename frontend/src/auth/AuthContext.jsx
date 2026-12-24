import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import * as api from "../api/client.js";

const AuthContext = createContext(null);

/**
 * Two portals, each with its own sign-in and its own session:
 *   claimant = policyholder (whose car was damaged), adjuster = insurance staff.
 * You can be signed in to both at once (e.g. a policyholder tab and a staff tab while testing).
 */
export const PORTALS = {
  claimant: { name: "Policyholder", home: "/my/claims", login: "/login", register: "/register" },
  adjuster: { name: "Insurance staff", home: "/review", login: "/staff/login", register: "/staff/register" },
};

export function AuthProvider({ children }) {
  // per portal: undefined = still checking, null = signed out, object = signed-in user
  const [users, setUsers] = useState({ claimant: undefined, adjuster: undefined });
  // which sign-up options the backend offers (staff sign-up only when an invite code is configured)
  const [signup, setSignup] = useState({ claimant_signup: true, staff_signup: false });
  const location = useLocation();
  const portal = api.portalForPath(location.pathname);

  const setPortalUser = useCallback((p, u) => setUsers((prev) => ({ ...prev, [p]: u })), []);

  useEffect(() => {
    api.getAuthConfig().then(setSignup, () => {});
    for (const p of Object.keys(PORTALS)) api.getMe(p).then((u) => setPortalUser(p, u), () => setPortalUser(p, null));
    const expired = (e) => setPortalUser(e.detail?.portal || "claimant", null);
    window.addEventListener("auth:expired", expired);
    return () => window.removeEventListener("auth:expired", expired);
  }, [setPortalUser]);

  const login = useCallback(
    async (p, email, password) => {
      const u = await api.login(email, password, p);
      setPortalUser(p, u);
      return u;
    },
    [setPortalUser],
  );

  const register = useCallback(
    async (p, data) => {
      const u = p === "adjuster" ? await api.registerStaff(data) : await api.register(data);
      setPortalUser(p, u);
      return u;
    },
    [setPortalUser],
  );

  const logout = useCallback(
    async (p) => {
      try {
        await api.logout(p);
      } finally {
        setPortalUser(p, null);
      }
    },
    [setPortalUser],
  );

  const value = useMemo(
    () => ({ users, portal, user: users[portal], signup, login, register, logout }),
    [users, portal, signup, login, register, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}

/** Renders children only when signed in to that role's portal; otherwise goes to that portal's sign-in page. */
export function RequireRole({ role, children }) {
  const { users } = useAuth();
  const location = useLocation();
  const user = users[role];
  if (user === undefined) return <p className="muted" role="status">Loading...</p>;
  if (!user) return <Navigate to={PORTALS[role].login} replace state={{ from: location.pathname }} />;
  return children;
}

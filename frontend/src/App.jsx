import { Link, Route, Routes } from "react-router-dom";
import { RequireRole } from "./auth/AuthContext.jsx";
import Layout from "./components/Layout.jsx";
import QueuePage from "./pages/adjuster/QueuePage.jsx";
import ReviewClaimPage from "./pages/adjuster/ReviewClaimPage.jsx";
import MyClaimPage from "./pages/claimant/MyClaimPage.jsx";
import MyClaimsPage from "./pages/claimant/MyClaimsPage.jsx";
import NewClaimPage from "./pages/claimant/NewClaimPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";
import StartPage from "./pages/StartPage.jsx";

function NotFound() {
  return (
    <div className="empty">
      <h1>Page not found</h1>
      <p>
        <Link to="/">Go to the start page</Link>
      </p>
    </div>
  );
}

const claimant = (el) => <RequireRole role="claimant">{el}</RequireRole>;
const adjuster = (el) => <RequireRole role="adjuster">{el}</RequireRole>;

export default function App() {
  return (
    <Routes>
      {/* full-screen split layout, no top bar */}
      <Route path="/login" element={<LoginPage portal="claimant" />} />
      <Route path="/register" element={<RegisterPage portal="claimant" />} />
      <Route path="/staff/login" element={<LoginPage portal="adjuster" />} />
      <Route path="/staff/register" element={<RegisterPage portal="adjuster" />} />

      <Route element={<Layout />}>
        <Route path="/" element={<StartPage />} />

        {/* Policyholder */}
        <Route path="/my/claims" element={claimant(<MyClaimsPage />)} />
        <Route path="/my/claims/new" element={claimant(<NewClaimPage />)} />
        <Route path="/my/claims/:claimId" element={claimant(<MyClaimPage />)} />

        {/* Insurance adjuster */}
        <Route path="/review" element={adjuster(<QueuePage />)} />
        <Route path="/review/claims/:claimId" element={adjuster(<ReviewClaimPage />)} />

        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

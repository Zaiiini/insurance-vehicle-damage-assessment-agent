import { Link } from "react-router-dom";
import { PORTALS, useAuth } from "../auth/AuthContext.jsx";

const CHOICES = [
  {
    portal: "claimant",
    title: "I'm a policyholder",
    text: "My vehicle was damaged. I want to report it, follow my claim and download the report.",
    cta: "Policyholder sign in",
  },
  {
    portal: "adjuster",
    title: "I'm insurance staff",
    text: "I review claims: correct the AI findings, then approve or reject. My name is recorded on every decision.",
    cta: "Staff sign in",
  },
];

/** "Who are you?" Each choice leads to its own sign-in page and its own session. */
export default function StartPage() {
  const { users, signup } = useAuth();
  return (
    <div className="start">
      <h1>Vehicle damage claims</h1>
      <p className="lead">Choose how you want to continue.</p>
      <div className="choices">
        {CHOICES.map((c) => {
          const signedIn = users[c.portal];
          const p = PORTALS[c.portal];
          return (
            <div key={c.portal} className="card choice">
              <h2 className="card-title">{c.title}</h2>
              <p className="muted">{c.text}</p>
              {signedIn ? (
                <Link className="btn btn-primary" to={p.home}>
                  Continue as {signedIn.name}
                </Link>
              ) : (
                <Link className="btn btn-primary" to={p.login}>
                  {c.cta}
                </Link>
              )}
              {!signedIn && c.portal === "claimant" && signup.claimant_signup && (
                <p className="choice-sub">
                  New here? <Link to={p.register}>Create an account</Link>
                </p>
              )}
              {!signedIn && c.portal === "adjuster" && signup.staff_signup && (
                <p className="choice-sub">
                  New staff member? <Link to={p.register}>Create a staff account</Link>
                </p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

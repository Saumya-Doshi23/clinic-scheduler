import { useEffect, useState } from "react";
import { api } from "./api.js";
import AuthLayout from "./AuthLayout.jsx";

const DEMO_ROLES = [
  ["patient", "Patient", "Book, see check-ups and reports"],
  ["doctor", "Doctor", "Today's patients and their history"],
  ["reception", "Reception", "Bookings, walk-ins, medicine stock"],
  ["admin", "Admin", "All records and the access log"],
];

const VIEWS = {
  login: { title: "Welcome back", action: "Log in", path: "/auth/login" },
  register: { title: "Create your patient account", action: "Create account", path: "/auth/register" },
  forgot: { title: "Reset your password", action: "Email me a reset link", path: "/auth/forgot-password" },
};

export default function Login({ onLogin, message }) {
  const [view, setView] = useState("login");
  const [error, setError] = useState("");
  const [info, setInfo] = useState(message);
  const [busy, setBusy] = useState(false);
  const { title, action, path } = VIEWS[view];
  const [demo, setDemo] = useState(null); // null until the server answers

  useEffect(() => {
    api("/config").then((config) => setDemo(config.demo)).catch(() => setDemo(false));
  }, []);

  async function enter(role) {
    setBusy(true);
    setError("");
    try {
      const data = await api("/auth/demo", { body: { role } });
      onLogin({ ...data, token: data.access_token });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  function show(next) {
    setView(next);
    setError("");
    setInfo("");
  }

  async function submit(event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.target));
    setBusy(true);
    setError("");
    try {
      const data = await api(path, { body });
      if (view !== "forgot") return onLogin({ ...data, token: data.access_token });
      setInfo(data.message);
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
  }

  if (demo === null) {
    return (
      <AuthLayout>
        <p className="muted" role="status">Loading…</p>
      </AuthLayout>
    );
  }

  if (demo) {
    return (
      <AuthLayout>
        <div className="demo">
          <h2>Try the live demo</h2>
          <p className="hint">Pick who you want to be. No password needed.</p>
          {DEMO_ROLES.map(([role, label, what]) => (
            <button key={role} type="button" disabled={busy} onClick={() => enter(role)}>
              <strong>{label}</strong>
              <small>{what}</small>
            </button>
          ))}
          {error && <p className="error" role="alert">{error}</p>}
          <p className="note">All patients here are made up. Changes are visible to other visitors and reset every night.</p>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <form onSubmit={submit} key={view}>
        <h2>{title}</h2>
        {view === "forgot" && <p className="hint">Enter your account email. The link works for 30 minutes.</p>}
        {info && <p className="success" role="status">{info}</p>}
        {view === "register" && (
          <label>
            Your name
            <input name="name" required minLength={2} maxLength={80} autoComplete="name" />
          </label>
        )}
        <label>
          Email
          <input name="email" type="email" required autoComplete="email" />
        </label>
        {view !== "forgot" && (
          <label>
            Password
            <input
              name="password"
              type="password"
              required
              minLength={view === "register" ? 8 : 1}
              autoComplete={view === "register" ? "new-password" : "current-password"}
            />
          </label>
        )}
        {view === "login" && (
          <button type="button" className="link forgot" onClick={() => show("forgot")}>
            Forgot password?
          </button>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{action}</button>
        <button type="button" className="link" onClick={() => show(view === "login" ? "register" : "login")}>
          {view === "login" ? "Create a new account" : "Back to log in"}
        </button>
        <p className="note">Demo project. Please do not enter real medical details.</p>
      </form>
    </AuthLayout>
  );
}

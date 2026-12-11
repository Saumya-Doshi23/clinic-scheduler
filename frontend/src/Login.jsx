import { useState } from "react";
import { api } from "./api.js";
import AuthLayout from "./AuthLayout.jsx";

const VIEWS = {
  login: { title: "Welcome back", action: "Log in", path: "/auth/login" },
  register: { title: "Set up your desk account", action: "Create account", path: "/auth/register" },
  forgot: { title: "Reset your password", action: "Email me a reset link", path: "/auth/forgot-password" },
};

export default function Login({ onLogin, message }) {
  const [view, setView] = useState("login");
  const [error, setError] = useState("");
  const [info, setInfo] = useState(message);
  const [busy, setBusy] = useState(false);
  const { title, action, path } = VIEWS[view];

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
      if (view !== "forgot") return onLogin({ token: data.access_token, name: data.name });
      setInfo(data.message);
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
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
        <p className="note">Demo project. Please do not enter real patient details.</p>
      </form>
    </AuthLayout>
  );
}

import { useState } from "react";
import { api } from "./api.js";

export default function Login({ onLogin }) {
  const [isNew, setIsNew] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.target));
    setBusy(true);
    setError("");
    try {
      const data = await api(isNew ? "/auth/register" : "/auth/login", { body });
      onLogin({ token: data.access_token, name: data.name });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <h1>Clinic Scheduler</h1>
      <p className="muted">Live appointment booking for front-desk staff.</p>
      <form onSubmit={submit} className="card">
        {isNew && (
          <label>
            Your name
            <input name="name" required minLength={2} maxLength={80} autoComplete="name" />
          </label>
        )}
        <label>
          Email
          <input name="email" type="email" required autoComplete="email" />
        </label>
        <label>
          Password
          <input
            name="password"
            type="password"
            required
            minLength={isNew ? 8 : 1}
            autoComplete={isNew ? "new-password" : "current-password"}
          />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>
          {isNew ? "Create account" : "Log in"}
        </button>
        <button type="button" className="link" onClick={() => { setIsNew(!isNew); setError(""); }}>
          {isNew ? "I already have an account" : "Create a new account"}
        </button>
      </form>
      <p className="muted small">Demo project. Please do not enter real patient details.</p>
    </main>
  );
}

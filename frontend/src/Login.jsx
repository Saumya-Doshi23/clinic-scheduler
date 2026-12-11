import { useState } from "react";
import { api } from "./api.js";
import Brand from "./Brand.jsx";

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
    <main className="auth">
      <section className="auth-art">
        <Brand />
        <div>
          <h1>Every desk sees the same day.</h1>
          <p>Book a slot at one counter and it fills in on every other screen straight away.</p>
        </div>
        <ul className="sample" aria-hidden="true">
          <li className="taken"><time>10:00</time>Ravi Patel</li>
          <li className="arriving"><time>10:30</time>Meera Joshi</li>
          <li><time>11:00</time>Free</li>
        </ul>
      </section>

      <section className="auth-form">
        <form onSubmit={submit}>
          <h2>{isNew ? "Set up your desk account" : "Welcome back"}</h2>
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
          <p className="note">Demo project. Please do not enter real patient details.</p>
        </form>
      </section>
    </main>
  );
}

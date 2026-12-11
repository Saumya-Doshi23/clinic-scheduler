import { useState } from "react";
import { api } from "./api.js";
import AuthLayout from "./AuthLayout.jsx";

export default function ResetPassword({ token, onDone }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.target);
    const password = form.get("password");
    if (password !== form.get("repeat")) return setError("The two passwords do not match");
    setBusy(true);
    setError("");
    try {
      const data = await api("/auth/reset-password", { body: { token, password } });
      onDone(data.message);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <AuthLayout>
      <form onSubmit={submit}>
        <h2>Choose a new password</h2>
        <label>
          New password
          <input name="password" type="password" required minLength={8} autoComplete="new-password" />
        </label>
        <label>
          Repeat new password
          <input name="repeat" type="password" required minLength={8} autoComplete="new-password" />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>Save new password</button>
        <button type="button" className="link" onClick={() => onDone("")}>Back to log in</button>
      </form>
    </AuthLayout>
  );
}

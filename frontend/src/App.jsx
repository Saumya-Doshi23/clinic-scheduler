import { useState } from "react";
import Login from "./Login.jsx";
import ResetPassword from "./ResetPassword.jsx";
import Shell from "./Shell.jsx";

// sessionStorage: the login ends when the tab closes.
const KEY = "clinic-session";

function load() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY));
    return saved?.role ? saved : null;
  } catch {
    return null;
  }
}

export default function App() {
  const [session, setSession] = useState(load);
  const [resetToken, setResetToken] = useState(() => window.location.hash.match(/^#reset=([\w-]+)/)?.[1]);
  const [message, setMessage] = useState("");

  function save(next) {
    if (next) sessionStorage.setItem(KEY, JSON.stringify(next));
    else sessionStorage.removeItem(KEY);
    setSession(next);
  }

  function finishReset(text) {
    window.history.replaceState(null, "", window.location.pathname);
    setResetToken(undefined);
    setMessage(text);
    save(null);
  }

  if (resetToken) return <ResetPassword token={resetToken} onDone={finishReset} />;
  if (!session) return <Login onLogin={save} message={message} />;
  return <Shell session={session} onLogout={() => save(null)} />;
}

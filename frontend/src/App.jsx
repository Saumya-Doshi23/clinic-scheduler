import { useState } from "react";
import Login from "./Login.jsx";
import Schedule from "./Schedule.jsx";

// sessionStorage: the login ends when the tab closes.
const KEY = "clinic-session";

function load() {
  try {
    return JSON.parse(sessionStorage.getItem(KEY));
  } catch {
    return null;
  }
}

export default function App() {
  const [session, setSession] = useState(load);

  function save(next) {
    if (next) sessionStorage.setItem(KEY, JSON.stringify(next));
    else sessionStorage.removeItem(KEY);
    setSession(next);
  }

  if (!session) return <Login onLogin={save} />;
  return <Schedule session={session} onLogout={() => save(null)} />;
}

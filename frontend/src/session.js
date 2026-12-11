import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "./api.js";

export const Session = createContext(null);

// The signed-in user, plus a `call` that logs out when the token stops working.
export function useSession() {
  const { session, logout } = useContext(Session);
  const call = useCallback(
    async (path, options) => {
      try {
        return await api(path, { ...options, token: session.token });
      } catch (err) {
        if (err.status === 401) logout();
        throw err;
      }
    },
    [session.token, logout],
  );
  return { ...session, logout, call };
}

// Loads a list and lets the page reload it after a change.
export function useLoad(path) {
  const { call } = useSession();
  const [state, setState] = useState({ path: null, data: null, error: "" });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let stale = false;
    call(path)
      .then((data) => !stale && setState({ path, data, error: "" }))
      .catch((err) => !stale && setState({ path, data: null, error: err.message }));
    return () => {
      stale = true;
    };
  }, [path, version, call]);

  const current = state.path === path;
  return {
    data: current ? state.data : null,
    error: current ? state.error : "",
    reload: useCallback(() => setVersion((v) => v + 1), []),
  };
}

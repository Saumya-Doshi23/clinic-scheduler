import { useEffect, useRef, useState } from "react";

// Keeps a WebSocket open and reconnects with a growing delay. Serverless hosts
// close long connections, so dropping and reconnecting is normal.
export function useLiveUpdates(token, onEvent, onExpired) {
  const [connected, setConnected] = useState(false);
  const handlers = useRef({});
  handlers.current = { onEvent, onExpired };

  useEffect(() => {
    let socket;
    let timer;
    let delay = 500;
    let stopped = false;

    function open() {
      const scheme = window.location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${scheme}://${window.location.host}/api/ws`);
      socket.onopen = () => socket.send(JSON.stringify({ token }));
      socket.onmessage = ({ data }) => {
        const event = JSON.parse(data);
        if (event.type === "ready") {
          delay = 500;
          setConnected(true);
        }
        handlers.current.onEvent(event);
      };
      socket.onclose = ({ code }) => {
        setConnected(false);
        if (stopped) return;
        if (code === 4401) return handlers.current.onExpired();
        timer = setTimeout(open, delay);
        delay = Math.min(delay * 2, 10000);
      };
    }

    open();
    return () => {
      stopped = true;
      clearTimeout(timer);
      socket.close();
    };
  }, [token]);

  return connected;
}

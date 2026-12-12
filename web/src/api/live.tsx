import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import { API_BASE } from "./client";

export const POLL_MS = 10_000;

/** Which queries an SSE topic makes stale. */
const INVALIDATES: Record<string, string[][]> = {
  arrival: [["status"], ["logistics"], ["overview"]],
  roster: [["status"], ["overview"], ["registration"], ["logistics"]],
  proposal: [["proposals"], ["audit"], ["overview"], ["logistics"], ["judging"], ["postevent"], ["promotion"]],
};

const LiveContext = createContext<{ connected: boolean }>({ connected: false });

/** Keeps one EventSource open while signed in; when it is down, pages poll instead. */
export function LiveProvider({ enabled, children }: { enabled: boolean; children: ReactNode }) {
  const qc = useQueryClient();
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    if (!enabled || typeof EventSource === "undefined") return;
    const source = new EventSource(`${API_BASE}/events/stream`, { withCredentials: true });
    const refresh = (topic: string) => () => {
      for (const key of INVALIDATES[topic] ?? []) void qc.invalidateQueries({ queryKey: key });
    };
    const handlers = Object.keys(INVALIDATES).map((topic) => [topic, refresh(topic)] as const);
    source.addEventListener("hello", () => setConnected(true));
    for (const [topic, handler] of handlers) source.addEventListener(topic, handler);
    source.onerror = () => setConnected(false); // EventSource retries on its own
    return () => {
      source.close();
      setConnected(false);
    };
  }, [enabled, qc]);

  return <LiveContext.Provider value={{ connected }}>{children}</LiveContext.Provider>;
}

export function useLive(): { connected: boolean; refetchInterval: number | false } {
  const { connected } = useContext(LiveContext);
  return { connected, refetchInterval: connected ? false : POLL_MS };
}

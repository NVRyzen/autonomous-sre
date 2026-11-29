import { useCallback, useEffect, useRef, useState } from "react";

/** Fetch `load` now and every `intervalMs` while `active`; `reload` refetches immediately. */
export function usePolling<T>(load: () => Promise<T>, intervalMs: number, active = true) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const loadRef = useRef(load);
  loadRef.current = load;

  const reload = useCallback(async () => {
    try {
      setData(await loadRef.current());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    reload();
    if (!active) return;
    const t = setInterval(reload, intervalMs);
    return () => clearInterval(t);
  }, [reload, intervalMs, active]);

  return { data, error, reload };
}

export type Route =
  | { page: "incidents"; id?: string }
  | { page: "new" }
  | { page: "audit" };

function parse(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/");
  if (parts[0] === "new") return { page: "new" };
  if (parts[0] === "audit") return { page: "audit" };
  if (parts[0] === "incidents" && parts[1]) return { page: "incidents", id: parts[1] };
  return { page: "incidents" };
}

export function useRoute(): [Route, (to: string) => void] {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const on = () => setRoute(parse(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return [route, (to: string) => (window.location.hash = to)];
}

export function timeAgo(iso: string): string {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${Math.floor(s)}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return new Date(iso).toLocaleDateString();
}

export const pct = (x: number) => `${Math.round(x * 100)}%`;
export const label = (s: string) => s.replace(/_/g, " ");

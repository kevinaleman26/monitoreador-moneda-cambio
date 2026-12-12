import type { AlertEvent, CurrencyCatalog, Pair, RatePoint, Rule, ScraperStatus } from "./types";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* respuesta sin JSON */
    }
    throw new Error(detail || `Error ${res.status}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const json = (body: unknown) => JSON.stringify(body);

export const api = {
  pairs: () => req<Pair[]>("/pairs"),
  createPair: (body: { base: string; quote: string; interval_seconds: number }) =>
    req<Pair>("/pairs", { method: "POST", body: json(body) }),
  updatePair: (id: number, body: Partial<Pick<Pair, "enabled" | "interval_seconds">>) =>
    req<Pair>(`/pairs/${id}`, { method: "PATCH", body: json(body) }),
  deletePair: (id: number) => req<void>(`/pairs/${id}`, { method: "DELETE" }),
  rates: (id: number, minutes: number) => req<RatePoint[]>(`/pairs/${id}/rates?minutes=${minutes}`),

  createRule: (pairId: number, body: Partial<Rule>) =>
    req<Rule>(`/pairs/${pairId}/rules`, { method: "POST", body: json(body) }),
  updateRule: (id: number, body: Partial<Rule>) => req<Rule>(`/rules/${id}`, { method: "PATCH", body: json(body) }),
  deleteRule: (id: number) => req<void>(`/rules/${id}`, { method: "DELETE" }),

  alerts: (limit = 30) => req<AlertEvent[]>(`/alerts?limit=${limit}`),
  currencies: () => req<CurrencyCatalog>("/currencies"),
  refreshCurrencies: () => req<{ queued: boolean }>("/currencies/refresh", { method: "POST" }),
  scraperStatus: () => req<ScraperStatus[]>("/scraper/status"),
  scrapeNow: (pairId?: number) => req<{ queued: boolean }>("/scrape-now", { method: "POST", body: json({ pair_id: pairId ?? null }) }),

  pushKey: () => req<{ publicKey: string }>("/push/public-key"),
  pushSubscribe: (sub: PushSubscriptionJSON) => req("/push/subscribe", { method: "POST", body: json(sub) }),
  pushUnsubscribe: (endpoint: string) => req("/push/unsubscribe", { method: "POST", body: json({ endpoint }) }),
  pushTest: () => req<{ sent: number }>("/push/test", { method: "POST" }),
};

/** Formatea un valor. `ref` decide los decimales (útil para variaciones: se usan los del valor de referencia). */
export function fmtValue(v: number | null | undefined, ref?: number | null): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const base = Math.abs(ref ?? v);
  const digits = base >= 100 ? 2 : base >= 1 ? 4 : 6;
  return v.toLocaleString("es-CO", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtTime(iso: string | null | undefined, withDate = false): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("es-CO", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    ...(withDate ? { day: "2-digit", month: "short" } : {}),
  });
}

export function describeRule(r: Pick<Rule, "condition" | "min_value" | "max_value">): string {
  switch (r.condition) {
    case "between":
      return `entre ${fmtValue(r.min_value)} y ${fmtValue(r.max_value)}`;
    case "outside":
      return `fuera de ${fmtValue(r.min_value)} – ${fmtValue(r.max_value)}`;
    case "above":
      return `≥ ${fmtValue(r.min_value)}`;
    case "below":
      return `≤ ${fmtValue(r.max_value)}`;
  }
}

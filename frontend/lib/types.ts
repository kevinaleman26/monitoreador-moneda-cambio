export type Condition = "between" | "outside" | "above" | "below";

export type Rule = {
  id: number;
  pair_id: number;
  name: string;
  condition: Condition;
  min_value: number | null;
  max_value: number | null;
  cooldown_minutes: number;
  enabled: boolean;
  is_active: boolean;
  last_triggered_at: string | null;
};

export type Pair = {
  id: number;
  base: string;
  quote: string;
  enabled: boolean;
  interval_seconds: number;
  latest: { value: number; scraped_at: string } | null;
  previous_value: number | null;
  rules: Rule[];
};

export type RatePoint = { value: number; scraped_at: string };

export type AlertEvent = {
  id: number;
  rule_id: number | null;
  pair_id: number;
  base: string | null;
  quote: string | null;
  value: number;
  message: string;
  created_at: string;
};

export type ScraperStatus = {
  pair_id: number;
  base: string | null;
  quote: string | null;
  ok: boolean;
  message: string;
  strategy: string;
  url: string;
  duration_ms: number;
  has_image: boolean;
  updated_at: string;
};

export type Currency = { code: string; name: string };

export type CurrencyCatalog = { source: "oanda" | "default"; updated_at: string | null; items: Currency[] };

export type StreamEvent =
  | { type: "hello"; rabbitmq: boolean }
  | ({ type: "rate"; previous_value: number | null } & { pair_id: number; base: string; quote: string; value: number; scraped_at: string })
  | ({ type: "alert" } & AlertEvent)
  | ({ type: "rule" } & Rule)
  | ({ type: "status" } & ScraperStatus);

export const CONDITION_LABELS: Record<Condition, string> = {
  between: "Dentro del rango (mín – máx)",
  outside: "Fuera del rango (< mín o > máx)",
  above: "Mayor o igual que (mín)",
  below: "Menor o igual que (máx)",
};

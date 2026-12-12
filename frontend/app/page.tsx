"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import PushToggle from "@/components/PushToggle";
import RateChart from "@/components/RateChart";
import { api, describeRule, fmtTime, fmtValue } from "@/lib/api";
import type { AlertEvent, Pair, RatePoint, StreamEvent } from "@/lib/types";
import { useStream } from "@/lib/useStream";

const RANGES = [
  { label: "15 min", minutes: 15 },
  { label: "1 h", minutes: 60 },
  { label: "6 h", minutes: 360 },
  { label: "24 h", minutes: 1440 },
  { label: "7 días", minutes: 10080 },
];

export default function Dashboard() {
  const [pairs, setPairs] = useState<Pair[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [minutes, setMinutes] = useState(60);
  const [points, setPoints] = useState<RatePoint[]>([]);
  const [alerts, setAlerts] = useState<AlertEvent[]>([]);
  const [toast, setToast] = useState<string | null>(null);
  const [flash, setFlash] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadPairs = useCallback(async () => {
    try {
      const data = await api.pairs();
      setPairs(data);
      setSelected((cur) => (cur !== null && data.some((p) => p.id === cur) ? cur : data[0]?.id ?? null));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    loadPairs();
    api.alerts(20).then(setAlerts).catch(() => {});
  }, [loadPairs]);

  useEffect(() => {
    if (selected === null) return;
    api.rates(selected, minutes).then(setPoints).catch(() => setPoints([]));
  }, [selected, minutes]);

  const { connected, rabbit } = useStream((e: StreamEvent) => {
    if (e.type === "rate") {
      setPairs((ps) =>
        ps.map((p) =>
          p.id === e.pair_id ? { ...p, previous_value: p.latest?.value ?? e.previous_value, latest: { value: e.value, scraped_at: e.scraped_at } } : p
        )
      );
      if (e.pair_id === selected) setPoints((pts) => [...pts, { value: e.value, scraped_at: e.scraped_at }]);
      setFlash(e.pair_id);
      setTimeout(() => setFlash(null), 1200);
    } else if (e.type === "alert") {
      setAlerts((a) => [e, ...a].slice(0, 20));
      setToast(`🔔 ${e.message}`);
      setTimeout(() => setToast(null), 6000);
    } else if (e.type === "rule") {
      setPairs((ps) =>
        ps.map((p) => (p.id === e.pair_id ? { ...p, rules: p.rules.map((r) => (r.id === e.id ? { ...r, ...e } : r)) } : p))
      );
    }
  });

  const current = pairs.find((p) => p.id === selected) ?? null;

  async function scrapeNow() {
    try {
      await api.scrapeNow(selected ?? undefined);
      setToast("Lectura solicitada al scraper (va por la cola)");
    } catch (e) {
      setToast(e instanceof Error ? e.message : String(e));
    }
    setTimeout(() => setToast(null), 4000);
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Dashboard</h1>
          <p className="muted">Tasas obtenidas por el web scraper (OANDA) y actualizadas en tiempo real.</p>
        </div>
        <div className="row gap wrap">
          <span className={connected ? "pill live" : "pill off"}>
            <i /> {connected ? "En vivo" : "Reconectando…"}
          </span>
          {rabbit === false && <span className="pill warn">RabbitMQ sin conexión</span>}
          <PushToggle compact />
        </div>
      </div>

      {error && <div className="alert-box">No se pudo hablar con el backend: {error}</div>}

      {pairs.length === 0 && !error && (
        <div className="card empty">
          No hay monedas configuradas. <Link href="/configuracion">Agrega una en Configuración</Link>.
        </div>
      )}

      <section className="cards">
        {pairs.map((p) => {
          const delta = p.latest && p.previous_value ? p.latest.value - p.previous_value : 0;
          const pct = p.latest && p.previous_value ? (delta / p.previous_value) * 100 : 0;
          const hits = p.rules.filter((r) => r.enabled && r.is_active).length;
          return (
            <button
              key={p.id}
              className={`card pair ${p.id === selected ? "selected" : ""} ${flash === p.id ? "flash" : ""} ${!p.enabled ? "disabled" : ""}`}
              onClick={() => setSelected(p.id)}
            >
              <div className="row between">
                <span className="pair-name">
                  {p.base} <span className="muted">→</span> {p.quote}
                </span>
                {hits > 0 && <span className="pill ok small">✔ {hits} condición(es)</span>}
                {!p.enabled && <span className="pill off small">pausado</span>}
              </div>
              <div className="pair-value">{fmtValue(p.latest?.value)}</div>
              <div className="row between small">
                <span className={delta > 0 ? "up" : delta < 0 ? "down" : "muted"}>
                  {delta > 0 ? "▲" : delta < 0 ? "▼" : "•"} {fmtValue(Math.abs(delta), p.latest?.value)} ({pct.toFixed(3).replace(".", ",")}%)
                </span>
                <span className="muted">{fmtTime(p.latest?.scraped_at)}</span>
              </div>
            </button>
          );
        })}
      </section>

      {current && (
        <section className="card">
          <div className="row between wrap gap">
            <h2>
              {current.base}/{current.quote} <span className="muted small">cada {current.interval_seconds}s</span>
            </h2>
            <div className="row gap wrap">
              <div className="segmented">
                {RANGES.map((r) => (
                  <button key={r.minutes} className={minutes === r.minutes ? "active" : ""} onClick={() => setMinutes(r.minutes)}>
                    {r.label}
                  </button>
                ))}
              </div>
              <button className="btn ghost" onClick={scrapeNow}>
                ⟳ Scrapear ahora
              </button>
            </div>
          </div>
          <RateChart points={points} rules={current.rules} />
          <div className="rules-legend">
            {current.rules.length === 0 && (
              <span className="muted small">
                Sin condiciones de aviso. <Link href="/configuracion">Configura una</Link>.
              </span>
            )}
            {current.rules.map((r) => (
              <span key={r.id} className={`pill small ${!r.enabled ? "off" : r.is_active ? "ok" : "rule"}`}>
                {r.name || "Regla"}: {describeRule(r)} {r.is_active ? "· se cumple" : ""}
              </span>
            ))}
          </div>
        </section>
      )}

      <section className="card">
        <h2>Últimos avisos</h2>
        {alerts.length === 0 ? (
          <p className="muted">Todavía no se ha cumplido ninguna condición.</p>
        ) : (
          <ul className="alerts">
            {alerts.map((a) => (
              <li key={a.id}>
                <span className="muted small">{fmtTime(a.created_at, true)}</span>
                <span>{a.message}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {toast && <div className="toast">{toast}</div>}
    </>
  );
}

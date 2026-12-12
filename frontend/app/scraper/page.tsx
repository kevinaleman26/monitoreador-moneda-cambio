"use client";

import { useEffect, useState } from "react";
import { api, fmtTime } from "@/lib/api";
import type { ScraperStatus, StreamEvent } from "@/lib/types";
import { useStream } from "@/lib/useStream";

const STEPS = [
  ["1", "Abre la fuente", "Chromium (Playwright) abre el conversor de OANDA para el par, p. ej. 1 USD → COP."],
  ["2", "Cookies y bloqueos", "Rechaza las cookies no esenciales si hay opción. Si el sitio pide verificación anti-bots, se detiene y espera (no la evade)."],
  ["3", "Extrae el valor", "Estrategias en cascada. OANDA: input del conversor, tabla «1 USD = … COP» y promedio diario."],
  ["4", "Lo publica en la cola", "Envía la lectura y una captura a RabbitMQ; el worker la guarda, evalúa tus reglas y notifica. También lee el catálogo de monedas de OANDA."],
];

export default function ScraperPage() {
  const [statuses, setStatuses] = useState<ScraperStatus[]>([]);

  useEffect(() => {
    api.scraperStatus().then(setStatuses).catch(() => {});
  }, []);

  const { connected } = useStream((e: StreamEvent) => {
    if (e.type !== "status") return;
    const { type: _t, ...status } = e;
    setStatuses((list) => {
      const others = list.filter((s) => s.pair_id !== status.pair_id);
      return [...others, status].sort((a, b) => a.pair_id - b.pair_id);
    });
  });

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Scraper en vivo</h1>
          <p className="muted">Lo que ve el navegador en cada lectura, incluso cuando corre headless dentro de Docker.</p>
        </div>
        <div className="row gap">
          <span className={connected ? "pill live" : "pill off"}>
            <i /> {connected ? "En vivo" : "Reconectando…"}
          </span>
          <button className="btn ghost" onClick={() => api.scrapeNow().catch(() => {})}>
            ⟳ Scrapear todo ahora
          </button>
        </div>
      </div>

      <section className="steps">
        {STEPS.map(([n, title, text]) => (
          <div key={n} className="card step">
            <span className="step-n">{n}</span>
            <b>{title}</b>
            <p className="muted small">{text}</p>
          </div>
        ))}
      </section>

      {statuses.length === 0 && <div className="card empty">El scraper todavía no ha reportado ninguna lectura.</div>}

      <section className="shots">
        {statuses.map((s) => (
          <article key={s.pair_id} className="card shot">
            <div className="row between wrap gap">
              <h2>
                {s.base}/{s.quote}
              </h2>
              <span className={s.ok ? "pill ok small" : "pill warn small"}>{s.ok ? "OK" : "Falló"}</span>
            </div>
            <p className="small">{s.message}</p>
            <p className="muted small">
              Estrategia: <b>{s.strategy || "—"}</b> · {s.duration_ms} ms · {fmtTime(s.updated_at, true)}
            </p>
            {s.has_image ? (
              <a href={`/api/scraper/snapshot/${s.pair_id}?t=${encodeURIComponent(s.updated_at)}`} target="_blank" rel="noreferrer">
                <img src={`/api/scraper/snapshot/${s.pair_id}?t=${encodeURIComponent(s.updated_at)}`} alt={`Captura del scraper para ${s.base}/${s.quote}`} />
              </a>
            ) : (
              <div className="empty">Sin captura</div>
            )}
            {s.url && <p className="muted small ellipsis">{s.url}</p>}
          </article>
        ))}
      </section>
    </>
  );
}

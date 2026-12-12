"use client";

import { useEffect, useState } from "react";
import PushToggle from "@/components/PushToggle";
import { api, describeRule, fmtTime, fmtValue } from "@/lib/api";
import { CONDITION_LABELS, type Condition, type CurrencyCatalog, type Pair, type Rule } from "@/lib/types";

const needsMin = (c: Condition) => c !== "below";
const needsMax = (c: Condition) => c !== "above";

export default function Configuracion() {
  const [pairs, setPairs] = useState<Pair[]>([]);
  const [catalog, setCatalog] = useState<CurrencyCatalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ base: "USD", quote: "COP", interval_seconds: 30 });

  async function reload() {
    try {
      setPairs(await api.pairs());
    } catch (e) {
      setError(msg(e));
    }
  }

  useEffect(() => {
    reload();
    api.currencies().then(setCatalog).catch(() => {});
  }, []);

  async function run(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
      await reload();
    } catch (e) {
      setError(msg(e));
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Configuración</h1>
          <p className="muted">Monedas a monitorear y condiciones bajo las que se te avisa.</p>
        </div>
      </div>

      {error && <div className="alert-box">{error}</div>}

      <section className="grid-2">
        <div className="card">
          <h2>Agregar moneda</h2>
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              run(() => api.createPair(form));
            }}
          >
            <div className="row gap">
              <label>
                Moneda base
                <CurrencySelect catalog={catalog} value={form.base} onChange={(base) => setForm({ ...form, base })} />
              </label>
              <span className="arrow">→</span>
              <label>
                Moneda destino
                <CurrencySelect catalog={catalog} value={form.quote} onChange={(quote) => setForm({ ...form, quote })} />
              </label>
            </div>
            <label>
              Consultar cada (segundos, mínimo 30)
              <input type="number" min={30} step={5} value={form.interval_seconds} onChange={(e) => setForm({ ...form, interval_seconds: Number(e.target.value) })} />
            </label>
            <p className="muted small">
              El scraper consultará 1 {form.base} → {form.quote} en el conversor de OANDA.{" "}
              {catalog?.source === "oanda"
                ? `Catálogo de OANDA: ${catalog.items.length} monedas (actualizado ${fmtTime(catalog.updated_at, true)}).`
                : "Lista provisional: el catálogo de OANDA aparecerá cuando el scraper lo lea."}{" "}
              <button
                type="button"
                className="linklike"
                onClick={() => api.refreshCurrencies().then(() => setError("Catálogo solicitado al scraper; recarga en unos segundos.")).catch((e) => setError(msg(e)))}
              >
                Actualizar catálogo
              </button>
            </p>
            <button className="btn primary" type="submit">
              Agregar
            </button>
          </form>
        </div>

        <div className="card">
          <h2>Notificaciones web</h2>
          <PushToggle />
          <p className="muted small">
            Funcionan en Chrome, Edge, Firefox y Safari (macOS). En iPhone/iPad primero instala la app con «Añadir a pantalla de inicio». Para que te
            lleguen desde otro dispositivo de la red necesitas servir la app por https.
          </p>
        </div>
      </section>

      {pairs.map((p) => (
        <PairEditor key={p.id} pair={p} run={run} />
      ))}
    </>
  );
}

function PairEditor({ pair, run }: { pair: Pair; run: (fn: () => Promise<unknown>) => void }) {
  const [interval, setIntervalSecs] = useState(pair.interval_seconds);
  const empty = { name: "", condition: "between" as Condition, min_value: "", max_value: "", cooldown_minutes: 30 };
  const [rule, setRule] = useState(empty);

  useEffect(() => setIntervalSecs(pair.interval_seconds), [pair.interval_seconds]);

  function submitRule(e: React.FormEvent) {
    e.preventDefault();
    run(async () => {
      await api.createRule(pair.id, {
        name: rule.name,
        condition: rule.condition,
        min_value: needsMin(rule.condition) && rule.min_value !== "" ? Number(rule.min_value) : null,
        max_value: needsMax(rule.condition) && rule.max_value !== "" ? Number(rule.max_value) : null,
        cooldown_minutes: Number(rule.cooldown_minutes),
      });
      setRule(empty);
    });
  }

  function fillFromCurrent() {
    const v = pair.latest?.value;
    if (!v) return;
    const step = v * 0.005;
    setRule({ ...rule, min_value: (v - step).toFixed(4), max_value: (v + step).toFixed(4) });
  }

  return (
    <section className="card">
      <div className="row between wrap gap">
        <h2>
          {pair.base} → {pair.quote}{" "}
          <span className="muted small">
            último: {fmtValue(pair.latest?.value)} · {fmtTime(pair.latest?.scraped_at, true)}
          </span>
        </h2>
        <div className="row gap wrap">
          <label className="switch">
            <input type="checkbox" checked={pair.enabled} onChange={(e) => run(() => api.updatePair(pair.id, { enabled: e.target.checked }))} />
            <span>{pair.enabled ? "Monitoreando" : "Pausado"}</span>
          </label>
          <label className="inline">
            cada
            <input type="number" min={30} step={5} value={interval} onChange={(e) => setIntervalSecs(Number(e.target.value))} />s
          </label>
          {interval !== pair.interval_seconds && (
            <button className="btn ghost" onClick={() => run(() => api.updatePair(pair.id, { interval_seconds: interval }))}>
              Guardar
            </button>
          )}
          <button
            className="btn danger"
            onClick={() => confirm(`¿Eliminar ${pair.base}/${pair.quote} y todo su historial?`) && run(() => api.deletePair(pair.id))}
          >
            Eliminar
          </button>
        </div>
      </div>

      <h3>Condiciones de aviso</h3>
      {pair.rules.length === 0 && <p className="muted small">Sin condiciones todavía.</p>}
      <ul className="rules">
        {pair.rules.map((r) => (
          <RuleRow key={r.id} rule={r} run={run} />
        ))}
      </ul>

      <form className="form rule-form" onSubmit={submitRule}>
        <input placeholder="Nombre (opcional), p. ej. «Dólar barato»" value={rule.name} onChange={(e) => setRule({ ...rule, name: e.target.value })} />
        <select value={rule.condition} onChange={(e) => setRule({ ...rule, condition: e.target.value as Condition })}>
          {(Object.keys(CONDITION_LABELS) as Condition[]).map((c) => (
            <option key={c} value={c}>
              {CONDITION_LABELS[c]}
            </option>
          ))}
        </select>
        {needsMin(rule.condition) && (
          <input type="number" step="any" placeholder="Mínimo" value={rule.min_value} onChange={(e) => setRule({ ...rule, min_value: e.target.value })} required />
        )}
        {needsMax(rule.condition) && (
          <input type="number" step="any" placeholder="Máximo" value={rule.max_value} onChange={(e) => setRule({ ...rule, max_value: e.target.value })} required />
        )}
        <label className="inline">
          esperar
          <input type="number" min={0} value={rule.cooldown_minutes} onChange={(e) => setRule({ ...rule, cooldown_minutes: Number(e.target.value) })} />
          min entre avisos
        </label>
        <div className="row gap">
          {pair.latest && (
            <button type="button" className="btn ghost" onClick={fillFromCurrent}>
              Usar valor actual ±0,5%
            </button>
          )}
          <button className="btn primary" type="submit">
            Añadir condición
          </button>
        </div>
      </form>
    </section>
  );
}

function CurrencySelect({ catalog, value, onChange }: { catalog: CurrencyCatalog | null; value: string; onChange: (code: string) => void }) {
  const items = catalog?.items ?? [];
  const known = items.some((c) => c.code === value);
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} required>
      {!known && <option value={value}>{value}</option>}
      {items.map((c) => (
        <option key={c.code} value={c.code}>
          {c.code} — {c.name}
        </option>
      ))}
    </select>
  );
}

function RuleRow({ rule, run }: { rule: Rule; run: (fn: () => Promise<unknown>) => void }) {
  return (
    <li className={`rule ${rule.is_active && rule.enabled ? "hit" : ""}`}>
      <label className="switch">
        <input type="checkbox" checked={rule.enabled} onChange={(e) => run(() => api.updateRule(rule.id, { enabled: e.target.checked }))} />
      </label>
      <div className="grow">
        <b>{rule.name || "Regla"}</b> — {describeRule(rule)}
        <div className="muted small">
          espera {rule.cooldown_minutes} min entre avisos · {rule.is_active ? "✔ se cumple ahora" : "no se cumple"}
          {rule.last_triggered_at && ` · último aviso ${fmtTime(rule.last_triggered_at, true)}`}
        </div>
      </div>
      <button className="btn danger small" onClick={() => run(() => api.deleteRule(rule.id))}>
        ✕
      </button>
    </li>
  );
}

function msg(e: unknown) {
  return e instanceof Error ? e.message : String(e);
}

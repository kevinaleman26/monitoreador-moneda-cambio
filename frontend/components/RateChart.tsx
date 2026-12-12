"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fmtTime, fmtValue } from "@/lib/api";
import type { RatePoint, Rule } from "@/lib/types";

type Props = { points: RatePoint[]; rules: Rule[] };

export default function RateChart({ points, rules }: Props) {
  const data = points.map((p) => ({ t: new Date(p.scraped_at).getTime(), v: p.value }));
  const active = rules.filter((r) => r.enabled);

  // Rango del eje Y: incluye los datos y los límites de las reglas, con un pequeño margen.
  const values = data.map((d) => d.v);
  for (const r of active) {
    if (r.min_value !== null) values.push(r.min_value);
    if (r.max_value !== null) values.push(r.max_value);
  }
  let lo = values.length ? Math.min(...values) : 0;
  let hi = values.length ? Math.max(...values) : 1;
  const pad = (hi - lo || Math.abs(hi) * 0.01 || 1) * 0.08;
  lo -= pad;
  hi += pad;

  if (data.length === 0) {
    return <div className="empty">Aún no hay lecturas para este par. El scraper publicará la primera en breve…</div>;
  }

  return (
    <ResponsiveContainer width="100%" height={340}>
      <AreaChart data={data} margin={{ top: 10, right: 16, left: 8, bottom: 0 }}>
        <defs>
          <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2563eb" stopOpacity={0.22} />
            <stop offset="100%" stopColor="#2563eb" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke="#e2e8f0" vertical={false} />
        <XAxis
          dataKey="t"
          type="number"
          scale="time"
          domain={["dataMin", "dataMax"]}
          tickFormatter={(t) => fmtTime(new Date(t).toISOString()).slice(0, 5)}
          stroke="#64748b"
          fontSize={12}
          minTickGap={40}
        />
        <YAxis
          domain={[lo, hi]}
          tickFormatter={(v) => fmtValue(v)}
          stroke="#64748b"
          fontSize={12}
          width={90}
          allowDataOverflow
        />
        <Tooltip
          contentStyle={{ background: "#ffffff", border: "1px solid #cbd5e1", borderRadius: 8, color: "#0f172a" }}
          labelFormatter={(t) => fmtTime(new Date(Number(t)).toISOString(), true)}
          formatter={(v: number) => [fmtValue(v), "Valor"]}
        />
        {active.map((r) => {
          // Verde: la condición se cumple ahora. Rojo: rangos de alerta «fuera». Azul: resto.
          const color = r.is_active ? "#16a34a" : r.condition === "outside" ? "#dc2626" : "#2563eb";
          if (r.condition === "between" && r.min_value !== null && r.max_value !== null) {
            return (
              <ReferenceArea key={r.id} y1={r.min_value} y2={r.max_value} fill={color} fillOpacity={0.12} stroke={color} strokeOpacity={0.4} strokeDasharray="4 4" />
            );
          }
          if (r.condition === "outside" && r.min_value !== null && r.max_value !== null) {
            return [
              <ReferenceLine key={`${r.id}-a`} y={r.min_value} stroke={color} strokeDasharray="4 4" />,
              <ReferenceLine key={`${r.id}-b`} y={r.max_value} stroke={color} strokeDasharray="4 4" />,
            ];
          }
          const y = r.condition === "above" ? r.min_value : r.max_value;
          return y !== null ? (
            <ReferenceLine key={r.id} y={y} stroke={color} strokeDasharray="4 4" label={{ value: r.condition === "above" ? "≥" : "≤", fill: color, position: "right" }} />
          ) : null;
        })}
        <Area type="monotone" dataKey="v" stroke="#2563eb" strokeWidth={2} fill="url(#fill)" isAnimationActive={false} dot={data.length < 40} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

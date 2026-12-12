"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { disablePush, enablePush, getPushState, type PushState } from "@/lib/push";

const HELP: Record<PushState, string> = {
  unsupported: "Este navegador no soporta notificaciones web. En iPhone instala primero la app (Compartir → Añadir a inicio).",
  insecure: "Las notificaciones sólo funcionan en https o en http://localhost.",
  denied: "Bloqueaste las notificaciones. Actívalas desde el candado de la barra de direcciones.",
  off: "Recibe un aviso en este dispositivo cuando una moneda cumpla tu condición.",
  on: "Este dispositivo recibirá los avisos aunque la pestaña esté cerrada.",
};

export default function PushToggle({ compact = false }: { compact?: boolean }) {
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    getPushState().then(setState);
  }, []);

  async function toggle() {
    setBusy(true);
    setMsg(null);
    try {
      setState(state === "on" ? await disablePush() : await enablePush());
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function test() {
    setBusy(true);
    try {
      const r = await api.pushTest();
      setMsg(r.sent > 0 ? `Notificación de prueba enviada a ${r.sent} dispositivo(s)` : "No hay dispositivos suscritos");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (state === null) return null;
  const canToggle = state === "on" || state === "off";

  return (
    <div className={compact ? "push compact" : "push"}>
      <div className="row gap">
        <button className={state === "on" ? "btn ok" : "btn primary"} disabled={!canToggle || busy} onClick={toggle}>
          {state === "on" ? "🔔 Notificaciones activas" : "🔕 Activar notificaciones"}
        </button>
        {state === "on" && (
          <button className="btn ghost" disabled={busy} onClick={test}>
            Probar
          </button>
        )}
      </div>
      {!compact && <p className="muted small">{HELP[state]}</p>}
      {compact && state !== "on" && state !== "off" && <p className="muted small">{HELP[state]}</p>}
      {msg && <p className="small">{msg}</p>}
    </div>
  );
}

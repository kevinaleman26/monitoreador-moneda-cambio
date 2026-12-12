"use client";

import { useEffect, useRef, useState } from "react";
import type { StreamEvent } from "./types";

/** Se conecta a /api/stream (Server-Sent Events) y entrega cada evento al callback. */
export function useStream(onEvent: (e: StreamEvent) => void) {
  const [connected, setConnected] = useState(false);
  const [rabbit, setRabbit] = useState<boolean | null>(null);
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    const es = new EventSource("/api/stream");
    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false); // EventSource reintenta solo
    es.onmessage = (msg) => {
      try {
        const data = JSON.parse(msg.data) as StreamEvent;
        if (data.type === "hello") setRabbit(data.rabbitmq);
        handler.current(data);
      } catch {
        /* evento malformado */
      }
    };
    return () => es.close();
  }, []);

  return { connected, rabbit };
}

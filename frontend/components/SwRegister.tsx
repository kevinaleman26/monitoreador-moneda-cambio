"use client";

import { useEffect } from "react";
import { registerSW } from "@/lib/push";

/** Registra el service worker (requisito para instalar la PWA y recibir notificaciones). */
export default function SwRegister() {
  useEffect(() => {
    registerSW();
  }, []);
  return null;
}

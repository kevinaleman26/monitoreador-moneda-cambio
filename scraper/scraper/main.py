"""Proceso del scraper (fuente: conversor de OANDA).

  python -m scraper.main                 # bucle: lee los pares del backend y publica en RabbitMQ
  python -m scraper.main --once USD COP  # una sola lectura, sin cola (ideal para la demo)
  python -m scraper.main --currencies    # imprime el catálogo de monedas de OANDA
  python -m scraper.main --headless      # sin ventana (así corre en Docker)
"""
import argparse
import asyncio
import json
import os
import random
import time
from dataclasses import dataclass

import aio_pika
import httpx
from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from .base import ScrapeResult
from .config import Config
from .oanda import OandaRateScraper


@dataclass
class PairJob:
    id: int | None
    base: str
    quote: str
    interval: int

    @property
    def key(self) -> str:
        return f"{self.base}/{self.quote}"


# --------------------------------------------------------------------------- navegador
async def open_browser(pw, cfg: Config) -> tuple[Browser, BrowserContext, Page]:
    print(f"[scraper] lanzando Chromium ({'headless' if cfg.headless else 'VISIBLE'})")
    browser = await pw.chromium.launch(
        headless=cfg.headless,
        slow_mo=cfg.slow_mo_ms,
        args=["--disable-blink-features=AutomationControlled", "--lang=en-US", "--no-default-browser-check"],
    )
    context = await browser.new_context(
        locale="en-US",
        user_agent=cfg.user_agent or None,
        viewport={"width": 1280, "height": 860},
    )
    page = await context.new_page()
    return browser, context, page


# --------------------------------------------------------------------------- pares
def fallback_pairs(cfg: Config) -> list[PairJob]:
    jobs = []
    for item in cfg.fallback_pairs.split(","):
        parts = [p.strip().upper() for p in item.split(":") if p.strip()]
        if len(parts) >= 2:
            interval = int(parts[2]) if len(parts) > 2 else 30
            jobs.append(PairJob(None, parts[0], parts[1], max(cfg.min_interval_seconds, interval)))
    return jobs


async def fetch_pairs(cfg: Config, client: httpx.AsyncClient) -> list[PairJob] | None:
    try:
        resp = await client.get(f"{cfg.backend_url}/api/pairs", timeout=5)
        resp.raise_for_status()
        return [
            PairJob(p["id"], p["base"], p["quote"], max(cfg.min_interval_seconds, int(p["interval_seconds"])))
            for p in resp.json()
            if p.get("enabled")
        ]
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        print(f"[scraper] no pude leer los pares del backend ({exc.__class__.__name__})")
        return None


# --------------------------------------------------------------------------- RabbitMQ
async def connect_mq(cfg: Config):
    for attempt in range(1, 61):
        try:
            conn = await aio_pika.connect_robust(cfg.rabbitmq_url)
            channel = await conn.channel()
            rates_args = {"x-max-length": cfg.queue_max_length, "x-overflow": "drop-head"}
            await channel.declare_queue(cfg.rates_queue, durable=True, arguments=rates_args)
            commands = await channel.declare_queue(
                cfg.commands_queue, durable=True, arguments={"x-max-length": 100, "x-overflow": "drop-head"}
            )
            print("[scraper] conectado a RabbitMQ")
            return conn, channel, commands
        except Exception as exc:  # noqa: BLE001
            print(f"[scraper] RabbitMQ no disponible ({exc.__class__.__name__}), reintento {attempt}/60")
            await asyncio.sleep(2)
    raise RuntimeError("No fue posible conectar con RabbitMQ")


async def publish(channel, queue_name: str, payload: dict) -> None:
    await channel.default_exchange.publish(
        aio_pika.Message(
            json.dumps(payload).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        ),
        routing_key=queue_name,
    )


# --------------------------------------------------------------------------- modos
async def run_once(cfg: Config, base: str, quote: str) -> None:
    async with async_playwright() as pw:
        browser, _, page = await open_browser(pw, cfg)
        result = await OandaRateScraper(page, cfg).scrape(base.upper(), quote.upper())
        print_result(result)
        if result.screenshot:
            os.makedirs(cfg.captures_dir, exist_ok=True)
            path = os.path.join(cfg.captures_dir, f"{base}_{quote}_{int(time.time())}.jpg".upper())
            with open(path, "wb") as fh:
                fh.write(result.screenshot)
            print(f"[scraper] captura guardada en {path}")
        if not cfg.headless:
            await page.wait_for_timeout(4000)
        await browser.close()


async def run_currencies(cfg: Config) -> None:
    async with async_playwright() as pw:
        browser, _, page = await open_browser(pw, cfg)
        items = await OandaRateScraper(page, cfg).fetch_currencies()
        for it in items:
            print(f"{it['code']:<8} {it['name']}")
        print(f"[scraper] {len(items)} monedas")
        await browser.close()


def print_result(r: ScrapeResult) -> None:
    status = "OK" if r.ok else ("BLOQUEADO" if r.blocked else "FALLÓ")
    print(f"[scraper] {status} {r.base}/{r.quote} → {r.value} | {r.strategy} | {r.duration_ms} ms | {r.message}")


async def run_loop(cfg: Config) -> None:
    conn, channel, commands_q = await connect_mq(cfg)
    client = httpx.AsyncClient()
    pairs: list[PairJob] = fallback_pairs(cfg)
    last_pairs_fetch = 0.0
    next_run: dict[str, float] = {}       # cuándo toca la próxima lectura de cada par
    last_request = 0.0                    # última petición a OANDA (cualquier par)
    blocked_until = 0.0
    backoff = cfg.block_backoff_seconds
    next_catalog = 0.0                    # cuándo volver a leer el catálogo de monedas

    async with async_playwright() as pw:
        browser, context, page = await open_browser(pw, cfg)
        scraper = OandaRateScraper(page, cfg)
        print("[scraper] fuente de datos: OANDA")
        try:
            while True:
                now = time.time()

                # 1) Refrescar la lista de pares configurados desde el backend.
                if now - last_pairs_fetch >= cfg.pairs_refresh_seconds:
                    fetched = await fetch_pairs(cfg, client)
                    if fetched is not None:
                        pairs = fetched
                    last_pairs_fetch = now

                # 2) Comandos enviados desde el dashboard (por la cola).
                while (msg := await commands_q.get(no_ack=True, fail=False)) is not None:
                    try:
                        cmd = json.loads(msg.body)
                    except json.JSONDecodeError:
                        continue
                    if cmd.get("action") == "refresh_currencies":
                        next_catalog = 0
                    else:
                        for p in pairs:
                            if cmd.get("pair_id") in (None, p.id):
                                next_run[p.key] = 0
                    print(f"[scraper] comando recibido: {cmd}")

                # 3) Si el sitio nos bloqueó, esperar (backoff exponencial).
                if now < blocked_until:
                    await asyncio.sleep(1)
                    continue

                if page.is_closed():
                    page = await context.new_page()
                    scraper = OandaRateScraper(page, cfg)

                # 4) Catálogo de monedas (al arrancar y cada CURRENCIES_REFRESH_HOURS).
                if now >= next_catalog:
                    try:
                        items = await scraper.fetch_currencies()
                    except Exception as exc:  # noqa: BLE001
                        print(f"[scraper] no pude leer el catálogo ({exc.__class__.__name__}: {exc})")
                        items = []
                    last_request = time.time()
                    if items:
                        await publish(channel, cfg.rates_queue, {"type": "currencies", "source": "oanda", "items": items})
                        next_catalog = last_request + cfg.currencies_refresh_hours * 3600
                    else:
                        next_catalog = last_request + 600   # reintento en 10 min

                # 5) Lecturas pendientes.
                due = [p for p in pairs if next_run.get(p.key, 0) <= time.time()]
                for job in due:
                    # Separación mínima entre peticiones + algo de azar.
                    gap = cfg.min_gap_seconds + random.uniform(0, cfg.jitter_seconds)
                    wait = last_request + gap - time.time()
                    if wait > 0:
                        await asyncio.sleep(wait)

                    result = await scraper.scrape(job.base, job.quote)
                    last_request = time.time()
                    next_run[job.key] = last_request + job.interval + random.uniform(0, cfg.jitter_seconds)
                    print_result(result)

                    await publish(channel, cfg.rates_queue, result.status_message())
                    if result.ok:
                        await publish(channel, cfg.rates_queue, result.rate_message())

                    if result.blocked:
                        blocked_until = time.time() + backoff
                        print(f"[scraper] pausa de {backoff}s por bloqueo del sitio")
                        backoff = min(backoff * 2, 3600)
                        break
                    backoff = cfg.block_backoff_seconds

                await asyncio.sleep(1)
        finally:
            await client.aclose()
            await browser.close()
            await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Scraper de tasas de cambio desde el conversor de OANDA")
    parser.add_argument("--once", nargs=2, metavar=("BASE", "QUOTE"), help="una sola lectura, p. ej. --once USD COP")
    parser.add_argument("--currencies", action="store_true", help="imprime el catálogo de monedas de OANDA")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--headless", action="store_true", help="sin ventana del navegador")
    mode.add_argument("--visible", action="store_true", help="mostrar la ventana del navegador")
    args = parser.parse_args()

    cfg = Config()
    if args.headless:
        cfg.headless = True
    if args.visible:
        cfg.headless = False

    try:
        if args.once:
            asyncio.run(run_once(cfg, *args.once))
        elif args.currencies:
            asyncio.run(run_currencies(cfg))
        else:
            asyncio.run(run_loop(cfg))
    except KeyboardInterrupt:
        print("\n[scraper] detenido")


if __name__ == "__main__":
    main()

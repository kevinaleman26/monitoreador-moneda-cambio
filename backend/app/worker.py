"""Worker: consume la cola `rates.raw`, guarda en la base de datos, evalúa
las reglas, envía notificaciones web y publica eventos para el dashboard.

Ejecutar:  python -m app.worker
"""
import asyncio
import json

import aio_pika

from .config import PURGE_EVERY_MINUTES, RETENTION_DAYS, WORKER_PREFETCH
from .db import SessionLocal, init_db
from .messaging import connect, declare
from .push import ensure_vapid
from .service import process_message, purge_old, seed_pairs


def handle(data: dict) -> list[dict]:
    session = SessionLocal()
    try:
        return process_message(session, data)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def purge() -> tuple[int, int]:
    session = SessionLocal()
    try:
        return purge_old(session)
    finally:
        session.close()


async def purge_loop() -> None:
    """Retención: cada PURGE_EVERY_MINUTES borra lo que tenga más de RETENTION_DAYS días."""
    while True:
        try:
            rates, alerts = await asyncio.to_thread(purge)
            if rates or alerts:
                print(f"[worker] retención {RETENTION_DAYS} días: {rates} lecturas y {alerts} avisos borrados")
        except Exception as exc:  # noqa: BLE001
            print(f"[worker] error en la limpieza: {exc}")
        await asyncio.sleep(PURGE_EVERY_MINUTES * 60)


async def main() -> None:
    init_db()
    session = SessionLocal()
    try:
        seed_pairs(session)
        ensure_vapid(session)
    finally:
        session.close()

    purge_task = asyncio.create_task(purge_loop())  # noqa: F841
    connection = await connect()
    channel = await connection.channel()
    # Prefetch: RabbitMQ no entrega más de N mensajes sin confirmar a este worker.
    await channel.set_qos(prefetch_count=WORKER_PREFETCH)
    rates_queue, _, events_exchange = await declare(channel)
    print(f"[worker] escuchando la cola '{rates_queue.name}' (prefetch={WORKER_PREFETCH})")

    async with rates_queue.iterator() as messages:
        async for message in messages:
            # requeue=False: un mensaje corrupto no se queda dando vueltas para siempre.
            async with message.process(requeue=False):
                try:
                    data = json.loads(message.body)
                except json.JSONDecodeError:
                    print("[worker] mensaje no es JSON, descartado")
                    continue
                events = await asyncio.to_thread(handle, data)
                for event in events:
                    await events_exchange.publish(
                        aio_pika.Message(json.dumps(event).encode(), content_type="application/json"),
                        routing_key="",
                    )
                    if event["type"] == "rate":
                        print(f"[worker] {event['base']}/{event['quote']} = {event['value']}")


if __name__ == "__main__":
    asyncio.run(main())

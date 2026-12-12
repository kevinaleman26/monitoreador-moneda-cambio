"""Conexión a RabbitMQ y declaración de colas/exchanges."""
import asyncio

import aio_pika

from .config import COMMANDS_QUEUE, EVENTS_EXCHANGE, QUEUE_MAX_LENGTH, RABBITMQ_URL, RATES_QUEUE

# drop-head: si la cola se llena, se descartan los mensajes más antiguos.
RATES_QUEUE_ARGS = {"x-max-length": QUEUE_MAX_LENGTH, "x-overflow": "drop-head"}
COMMANDS_QUEUE_ARGS = {"x-max-length": 100, "x-overflow": "drop-head"}


async def connect(retries: int = 60) -> aio_pika.abc.AbstractRobustConnection:
    for attempt in range(1, retries + 1):
        try:
            return await aio_pika.connect_robust(RABBITMQ_URL)
        except Exception as exc:  # noqa: BLE001
            if attempt == retries:
                raise
            print(f"[mq] RabbitMQ no disponible ({exc.__class__.__name__}), reintento {attempt}/{retries}")
            await asyncio.sleep(2)
    raise RuntimeError("unreachable")


async def declare(channel: aio_pika.abc.AbstractChannel):
    rates = await channel.declare_queue(RATES_QUEUE, durable=True, arguments=RATES_QUEUE_ARGS)
    commands = await channel.declare_queue(COMMANDS_QUEUE, durable=True, arguments=COMMANDS_QUEUE_ARGS)
    events = await channel.declare_exchange(EVENTS_EXCHANGE, aio_pika.ExchangeType.FANOUT, durable=True)
    return rates, commands, events

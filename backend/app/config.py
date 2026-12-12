"""Configuración del backend (todo por variables de entorno)."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/monitor.db")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://monitor:monitor@localhost:5672/")

# Cola donde el scraper deja las lecturas (rates.raw) y comandos hacia el scraper.
RATES_QUEUE = os.getenv("RATES_QUEUE", "rates.raw")
COMMANDS_QUEUE = os.getenv("COMMANDS_QUEUE", "scrape.commands")
# Exchange fanout donde el worker publica eventos ya procesados (para el tiempo real).
EVENTS_EXCHANGE = os.getenv("EVENTS_EXCHANGE", "rates.events")

# Límite de mensajes en la cola: si el scraper produce más de lo que se consume,
# RabbitMQ descarta los más viejos en lugar de crecer sin control.
QUEUE_MAX_LENGTH = int(os.getenv("QUEUE_MAX_LENGTH", "5000"))
# Prefetch del worker: cuántos mensajes procesa a la vez.
WORKER_PREFETCH = int(os.getenv("WORKER_PREFETCH", "10"))
# Si llegan dos lecturas del mismo par con menos de N segundos, se descarta la segunda.
MIN_SECONDS_BETWEEN_RATES = float(os.getenv("MIN_SECONDS_BETWEEN_RATES", "5"))

# Pares que se crean la primera vez que arranca (formato BASE:QUOTE separados por coma).
DEFAULT_PAIRS = os.getenv("DEFAULT_PAIRS", "USD:COP")
DEFAULT_INTERVAL_SECONDS = int(os.getenv("DEFAULT_INTERVAL_SECONDS", "30"))
MIN_INTERVAL_SECONDS = int(os.getenv("MIN_INTERVAL_SECONDS", "30"))

# Retención: el worker borra lecturas y avisos con más de N días.
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "7"))
PURGE_EVERY_MINUTES = int(os.getenv("PURGE_EVERY_MINUTES", "60"))

# Web Push (VAPID). Si no se definen, se generan y guardan en la base de datos.
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "").strip()
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "").strip()
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:admin@monitoreador.local")

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]

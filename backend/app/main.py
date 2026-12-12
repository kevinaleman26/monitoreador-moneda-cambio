"""API REST + Server-Sent Events.

Ejecutar:  uvicorn app.main:app --reload --port 8000
"""
import asyncio
import json
from contextlib import asynccontextmanager

import aio_pika
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import push, rules
from .config import CORS_ORIGINS, MIN_INTERVAL_SECONDS
from .db import SessionLocal, init_db
from .messaging import connect, declare
from .models import AlertEvent, AlertRule, Currency, Pair, PushSubscription, ScrapeStatus
from .serialize import alert_dict, iso, pair_dict, rule_dict, status_dict
from .service import latest_two, rates_since, seed_pairs

# Lista de respaldo mientras el scraper no haya leído el catálogo real de OANDA.
COMMON_CURRENCIES = [
    ("USD", "Dólar estadounidense"), ("COP", "Peso colombiano"), ("EUR", "Euro"),
    ("MXN", "Peso mexicano"), ("PAB", "Balboa panameño"), ("BRL", "Real brasileño"),
    ("ARS", "Peso argentino"), ("CLP", "Peso chileno"), ("PEN", "Sol peruano"),
    ("GBP", "Libra esterlina"), ("JPY", "Yen japonés"), ("CAD", "Dólar canadiense"),
    ("CHF", "Franco suizo"), ("CNY", "Yuan chino"), ("VES", "Bolívar venezolano"),
    ("CRC", "Colón costarricense"), ("GTQ", "Quetzal guatemalteco"), ("DOP", "Peso dominicano"),
    ("UYU", "Peso uruguayo"), ("BTC", "Bitcoin"),
]


# --------------------------------------------------------------------------- tiempo real
class Broadcaster:
    """Reparte los eventos del exchange `rates.events` a cada navegador conectado por SSE."""

    def __init__(self) -> None:
        self.clients: set[asyncio.Queue] = set()
        self.channel: aio_pika.abc.AbstractChannel | None = None
        self.commands_queue_name: str | None = None
        self.connected = False

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self.clients.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.clients.discard(q)

    def publish_local(self, event: dict) -> None:
        for q in list(self.clients):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass  # cliente lento: se pierde el evento, no bloquea a los demás

    async def run(self) -> None:
        connection = await connect(retries=10_000)
        self.channel = await connection.channel()
        _, commands, exchange = await declare(self.channel)
        self.commands_queue_name = commands.name
        # Cola exclusiva y temporal por cada instancia de la API.
        queue = await self.channel.declare_queue("", exclusive=True, auto_delete=True)
        await queue.bind(exchange)
        self.connected = True
        print("[api] conectado a RabbitMQ, escuchando eventos")
        async with queue.iterator() as it:
            async for message in it:
                async with message.process():
                    try:
                        self.publish_local(json.loads(message.body))
                    except json.JSONDecodeError:
                        pass

    async def send_command(self, command: dict) -> bool:
        if not self.channel or not self.commands_queue_name:
            return False
        await self.channel.default_exchange.publish(
            aio_pika.Message(json.dumps(command).encode(), content_type="application/json"),
            routing_key=self.commands_queue_name,
        )
        return True


broadcaster = Broadcaster()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as s:
        seed_pairs(s)
        push.ensure_vapid(s)
    task = asyncio.create_task(broadcaster.run())
    yield
    task.cancel()


app = FastAPI(title="Monitoreador de moneda de cambio", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# --------------------------------------------------------------------------- esquemas
class PairIn(BaseModel):
    base: str = Field(min_length=2, max_length=12)
    quote: str = Field(min_length=2, max_length=12)
    interval_seconds: int = 30
    enabled: bool = True


class PairPatch(BaseModel):
    interval_seconds: int | None = None
    enabled: bool | None = None


class RuleIn(BaseModel):
    name: str = ""
    condition: str = "between"
    min_value: float | None = None
    max_value: float | None = None
    cooldown_minutes: int = Field(default=30, ge=0, le=7 * 24 * 60)
    enabled: bool = True


class RulePatch(BaseModel):
    name: str | None = None
    condition: str | None = None
    min_value: float | None = None
    max_value: float | None = None
    cooldown_minutes: int | None = Field(default=None, ge=0, le=7 * 24 * 60)
    enabled: bool | None = None


class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubIn(BaseModel):
    endpoint: str
    keys: PushKeys


class EndpointIn(BaseModel):
    endpoint: str


class ScrapeNowIn(BaseModel):
    pair_id: int | None = None


# --------------------------------------------------------------------------- endpoints
@app.get("/api/health")
def health():
    return {"ok": True, "rabbitmq": broadcaster.connected, "sse_clients": len(broadcaster.clients)}


@app.get("/api/currencies")
def currencies(db: Session = Depends(get_db)):
    """Catálogo de monedas de OANDA (el scraper lo lee del desplegable del conversor)."""
    rows = db.scalars(select(Currency).order_by(Currency.code)).all()
    if rows:
        return {
            "source": "oanda",
            "updated_at": iso(max(r.updated_at for r in rows)),
            "items": [{"code": r.code, "name": r.name} for r in rows],
        }
    return {"source": "default", "updated_at": None, "items": [{"code": c, "name": n} for c, n in COMMON_CURRENCIES]}


@app.post("/api/currencies/refresh")
async def refresh_currencies():
    ok = await broadcaster.send_command({"action": "refresh_currencies"})
    if not ok:
        raise HTTPException(503, "RabbitMQ no está disponible")
    return {"queued": True}


def _pair_out(db: Session, p: Pair) -> dict:
    latest, previous = latest_two(db, p.id)
    return pair_dict(p, latest, previous)


@app.get("/api/pairs")
def list_pairs(db: Session = Depends(get_db)):
    pairs = db.scalars(select(Pair).order_by(Pair.id)).all()
    return [_pair_out(db, p) for p in pairs]


@app.post("/api/pairs", status_code=201)
def create_pair(body: PairIn, db: Session = Depends(get_db)):
    base, quote = body.base.upper(), body.quote.upper()
    if not (base.isalnum() and quote.isalnum()):
        raise HTTPException(400, "Código de moneda inválido")
    if base == quote:
        raise HTTPException(400, "La moneda base y la de destino deben ser distintas")
    catalog = set(db.scalars(select(Currency.code)).all())
    if catalog:
        missing = [c for c in (base, quote) if c not in catalog]
        if missing:
            raise HTTPException(400, f"{', '.join(missing)} no está en el catálogo de monedas de OANDA")
    pair = Pair(base=base, quote=quote, enabled=body.enabled,
                interval_seconds=max(MIN_INTERVAL_SECONDS, body.interval_seconds))
    db.add(pair)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"El par {base}/{quote} ya existe")
    db.refresh(pair)
    return _pair_out(db, pair)


@app.patch("/api/pairs/{pair_id}")
def update_pair(pair_id: int, body: PairPatch, db: Session = Depends(get_db)):
    pair = db.get(Pair, pair_id) or _404("Par")
    if body.interval_seconds is not None:
        pair.interval_seconds = max(MIN_INTERVAL_SECONDS, body.interval_seconds)
    if body.enabled is not None:
        pair.enabled = body.enabled
    db.commit()
    return _pair_out(db, pair)


@app.delete("/api/pairs/{pair_id}", status_code=204)
def delete_pair(pair_id: int, db: Session = Depends(get_db)):
    pair = db.get(Pair, pair_id) or _404("Par")
    db.delete(pair)
    db.commit()
    return Response(status_code=204)


@app.get("/api/pairs/{pair_id}/rates")
def get_rates(pair_id: int, minutes: int = Query(60, ge=1, le=60 * 24 * 31), db: Session = Depends(get_db)):
    db.get(Pair, pair_id) or _404("Par")
    return [
        {"value": r.value, "scraped_at": r.scraped_at.isoformat(timespec="seconds") + "Z"}
        for r in rates_since(db, pair_id, minutes)
    ]


@app.post("/api/pairs/{pair_id}/rules", status_code=201)
def create_rule(pair_id: int, body: RuleIn, db: Session = Depends(get_db)):
    db.get(Pair, pair_id) or _404("Par")
    error = rules.validate_rule(body.condition, body.min_value, body.max_value)
    if error:
        raise HTTPException(400, error)
    rule = AlertRule(pair_id=pair_id, **body.model_dump())
    db.add(rule)
    db.commit()
    return rule_dict(rule)


@app.patch("/api/rules/{rule_id}")
def update_rule(rule_id: int, body: RulePatch, db: Session = Depends(get_db)):
    rule = db.get(AlertRule, rule_id) or _404("Regla")
    changes = body.model_dump(exclude_unset=True)
    merged = {
        "condition": changes.get("condition", rule.condition),
        "min_value": changes.get("min_value", rule.min_value),
        "max_value": changes.get("max_value", rule.max_value),
    }
    error = rules.validate_rule(**merged)
    if error:
        raise HTTPException(400, error)
    for k, v in changes.items():
        setattr(rule, k, v)
    if {"condition", "min_value", "max_value"} & changes.keys():
        rule.is_active = False  # condición nueva: se vuelve a evaluar desde cero
    db.commit()
    return rule_dict(rule)


@app.delete("/api/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.get(AlertRule, rule_id) or _404("Regla")
    db.delete(rule)
    db.commit()
    return Response(status_code=204)


@app.get("/api/alerts")
def list_alerts(limit: int = Query(30, ge=1, le=500), db: Session = Depends(get_db)):
    events = db.scalars(select(AlertEvent).order_by(AlertEvent.created_at.desc()).limit(limit)).all()
    pairs = {p.id: p for p in db.scalars(select(Pair)).all()}
    return [alert_dict(e, pairs.get(e.pair_id)) for e in events]


# ------------------------------------------------------------------ scraper
@app.get("/api/scraper/status")
def scraper_status(db: Session = Depends(get_db)):
    pairs = {p.id: p for p in db.scalars(select(Pair)).all()}
    return [status_dict(s, pairs.get(s.pair_id)) for s in db.scalars(select(ScrapeStatus)).all()]


@app.get("/api/scraper/snapshot/{pair_id}")
def scraper_snapshot(pair_id: int, db: Session = Depends(get_db)):
    status = db.get(ScrapeStatus, pair_id)
    if not status or not status.image:
        raise HTTPException(404, "Sin captura todavía")
    return Response(status.image, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/scrape-now")
async def scrape_now(body: ScrapeNowIn):
    ok = await broadcaster.send_command({"action": "scrape", "pair_id": body.pair_id})
    if not ok:
        raise HTTPException(503, "RabbitMQ no está disponible")
    return {"queued": True}


# ------------------------------------------------------------------ push
@app.get("/api/push/public-key")
def push_public_key(db: Session = Depends(get_db)):
    _, public = push.ensure_vapid(db)
    return {"publicKey": public}


@app.post("/api/push/subscribe", status_code=201)
def push_subscribe(body: PushSubIn, request: Request, db: Session = Depends(get_db)):
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub is None:
        sub = PushSubscription(endpoint=body.endpoint)
        db.add(sub)
    sub.p256dh = body.keys.p256dh
    sub.auth = body.keys.auth
    sub.user_agent = request.headers.get("user-agent", "")[:500]
    db.commit()
    return {"ok": True}


@app.post("/api/push/unsubscribe")
def push_unsubscribe(body: EndpointIn, db: Session = Depends(get_db)):
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub:
        db.delete(sub)
        db.commit()
    return {"ok": True}


@app.post("/api/push/test")
def push_test(db: Session = Depends(get_db)):
    sent = push.send_to_all(db, {
        "title": "✅ Notificaciones activas",
        "body": "Así se verán los avisos cuando una moneda cumpla tu condición.",
        "tag": "test",
        "url": "/",
    })
    return {"sent": sent}


# ------------------------------------------------------------------ SSE
@app.get("/api/stream")
async def stream(request: Request):
    queue = broadcaster.subscribe()

    async def gen():
        try:
            yield "retry: 3000\n\n"
            yield f"data: {json.dumps({'type': 'hello', 'rabbitmq': broadcaster.connected})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"  # mantiene viva la conexión
        finally:
            broadcaster.unsubscribe(queue)

    headers = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no", "Connection": "keep-alive"}
    return StreamingResponse(gen(), media_type="text/event-stream", headers=headers)


def _404(what: str):
    raise HTTPException(404, f"{what} no encontrado")

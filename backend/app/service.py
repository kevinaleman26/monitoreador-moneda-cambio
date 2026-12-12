"""Lógica de negocio compartida por la API y el worker."""
import base64
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import push, rules
from .config import DEFAULT_INTERVAL_SECONDS, DEFAULT_PAIRS, MIN_SECONDS_BETWEEN_RATES, RETENTION_DAYS
from .models import AlertEvent, Currency, Pair, Rate, ScrapeStatus
from .serialize import alert_dict, iso, rule_dict, status_dict


def parse_dt(value: str | None) -> datetime:
    """ISO 8601 -> datetime UTC sin zona."""
    if not value:
        return datetime.utcnow()
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.utcnow()
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def seed_pairs(session: Session) -> None:
    if session.scalar(select(Pair.id).limit(1)) is not None:
        return
    for item in DEFAULT_PAIRS.split(","):
        if ":" not in item:
            continue
        base, quote = (x.strip().upper() for x in item.split(":", 1))
        session.add(Pair(base=base, quote=quote, interval_seconds=DEFAULT_INTERVAL_SECONDS))
        print(f"[seed] par creado {base}/{quote}")
    try:
        session.commit()
    except IntegrityError:  # la API y el worker arrancaron a la vez y el otro ya los creó
        session.rollback()


def find_pair(session: Session, base: str, quote: str) -> Pair | None:
    return session.scalar(select(Pair).where(Pair.base == base.upper(), Pair.quote == quote.upper()))


def process_rate(session: Session, data: dict) -> list[dict]:
    """Guarda una lectura, evalúa reglas y envía notificaciones. Devuelve eventos para el tiempo real."""
    pair = find_pair(session, data.get("base", ""), data.get("quote", ""))
    if pair is None:
        print(f"[worker] par desconocido {data.get('base')}/{data.get('quote')}, se ignora")
        return []
    try:
        value = float(data["value"])
    except (KeyError, TypeError, ValueError):
        print(f"[worker] valor inválido: {data!r}")
        return []
    if value <= 0:
        return []

    scraped_at = parse_dt(data.get("scraped_at"))

    # Control de flujo: descartar lecturas demasiado seguidas del mismo par.
    last = session.scalar(select(Rate).where(Rate.pair_id == pair.id).order_by(Rate.scraped_at.desc()).limit(1))
    if last and abs((scraped_at - last.scraped_at).total_seconds()) < MIN_SECONDS_BETWEEN_RATES:
        print(f"[worker] lectura de {pair.base}/{pair.quote} descartada (muy seguida)")
        return []

    rate = Rate(
        pair_id=pair.id,
        value=value,
        source=data.get("source", "oanda"),
        strategy=str(data.get("strategy", ""))[:80],
        scraped_at=scraped_at,
    )
    session.add(rate)

    now = datetime.utcnow()
    events: list[dict] = [
        {
            "type": "rate",
            "pair_id": pair.id,
            "base": pair.base,
            "quote": pair.quote,
            "value": value,
            "previous_value": last.value if last else None,
            "scraped_at": iso(scraped_at),
        }
    ]
    notifications: list[dict] = []
    for rule in pair.rules:
        was_active = rule.is_active
        if rules.should_fire(rule, value, now):
            label = rule.name or f"{pair.base}/{pair.quote}"
            msg = f"{pair.base}/{pair.quote} = {rules.fmt(value)} ({rules.describe(rule)})"
            ev = AlertEvent(rule_id=rule.id, pair_id=pair.id, value=value, message=msg)
            session.add(ev)
            session.flush()
            events.append({"type": "alert", **alert_dict(ev, pair)})
            notifications.append(
                {
                    "title": f"🔔 {label}",
                    "body": msg,
                    "tag": f"rule-{rule.id}",
                    "url": "/",
                    "pair_id": pair.id,
                    "value": value,
                }
            )
        if was_active != rule.is_active:
            events.append({"type": "rule", **rule_dict(rule)})
    session.commit()

    for n in notifications:
        sent = push.send_to_all(session, n)
        print(f"[worker] alerta '{n['body']}' enviada a {sent} dispositivo(s)")
    return events


def process_status(session: Session, data: dict) -> list[dict]:
    pair = find_pair(session, data.get("base", ""), data.get("quote", ""))
    if pair is None:
        return []
    status = session.get(ScrapeStatus, pair.id) or ScrapeStatus(pair_id=pair.id)
    status.ok = bool(data.get("ok"))
    status.message = str(data.get("message", ""))[:2000]
    status.strategy = str(data.get("strategy", ""))[:80]
    status.url = str(data.get("url", ""))[:2000]
    status.duration_ms = int(data.get("duration_ms") or 0)
    status.updated_at = datetime.utcnow()
    shot = data.get("screenshot_b64")
    if shot:
        try:
            status.image = base64.b64decode(shot)
        except Exception:  # noqa: BLE001
            pass
    session.add(status)
    session.commit()
    return [{"type": "status", **status_dict(status, pair)}]


def process_currencies(session: Session, data: dict) -> list[dict]:
    """Reemplaza el catálogo de monedas por el que leyó el scraper en OANDA."""
    items = [i for i in data.get("items", []) if isinstance(i, dict) and i.get("code")]
    if not items:
        return []
    now = datetime.utcnow()
    codes = set()
    for it in items:
        code = str(it["code"]).upper()[:12]
        codes.add(code)
        row = session.get(Currency, code) or Currency(code=code)
        row.name = str(it.get("name") or code)[:120]
        row.updated_at = now
        session.add(row)
    session.execute(delete(Currency).where(Currency.code.not_in(codes)))
    session.commit()
    print(f"[worker] catálogo de monedas de OANDA actualizado: {len(codes)} monedas")
    return [{"type": "currencies", "count": len(codes), "updated_at": iso(now)}]


def process_message(session: Session, data: dict) -> list[dict]:
    kind = data.get("type", "rate")
    if kind == "currencies":
        return process_currencies(session, data)
    if kind == "rate":
        return process_rate(session, data)
    if kind == "status":
        return process_status(session, data)
    print(f"[worker] tipo de mensaje desconocido: {kind}")
    return []


def latest_two(session: Session, pair_id: int):
    rows = session.scalars(
        select(Rate).where(Rate.pair_id == pair_id).order_by(Rate.scraped_at.desc()).limit(2)
    ).all()
    latest = rows[0] if rows else None
    previous = rows[1] if len(rows) > 1 else None
    return latest, previous


def rates_since(session: Session, pair_id: int, minutes: int, limit: int = 2000) -> list[Rate]:
    since = datetime.utcnow() - timedelta(minutes=minutes)
    rows = session.scalars(
        select(Rate)
        .where(Rate.pair_id == pair_id, Rate.scraped_at >= since)
        .order_by(Rate.scraped_at.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


def purge_old(session: Session) -> tuple[int, int]:
    """Borra lecturas y avisos más antiguos que RETENTION_DAYS. Devuelve (lecturas, avisos) borrados."""
    cutoff = datetime.utcnow() - timedelta(days=RETENTION_DAYS)
    rates = session.execute(delete(Rate).where(Rate.scraped_at < cutoff)).rowcount or 0
    alerts = session.execute(delete(AlertEvent).where(AlertEvent.created_at < cutoff)).rowcount or 0
    session.commit()
    return rates, alerts

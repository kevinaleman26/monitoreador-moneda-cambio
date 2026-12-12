"""Conversión de modelos a diccionarios JSON."""
from datetime import datetime

from .models import AlertEvent, AlertRule, Pair, ScrapeStatus


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") + "Z" if dt else None


def rule_dict(r: AlertRule) -> dict:
    return {
        "id": r.id,
        "pair_id": r.pair_id,
        "name": r.name,
        "condition": r.condition,
        "min_value": r.min_value,
        "max_value": r.max_value,
        "cooldown_minutes": r.cooldown_minutes,
        "enabled": r.enabled,
        "is_active": r.is_active,
        "last_triggered_at": iso(r.last_triggered_at),
    }


def pair_dict(p: Pair, latest=None, previous=None) -> dict:
    return {
        "id": p.id,
        "base": p.base,
        "quote": p.quote,
        "enabled": p.enabled,
        "interval_seconds": p.interval_seconds,
        "latest": {"value": latest.value, "scraped_at": iso(latest.scraped_at)} if latest else None,
        "previous_value": previous.value if previous else None,
        "rules": [rule_dict(r) for r in p.rules],
    }


def alert_dict(e: AlertEvent, pair: Pair | None = None) -> dict:
    return {
        "id": e.id,
        "rule_id": e.rule_id,
        "pair_id": e.pair_id,
        "base": pair.base if pair else None,
        "quote": pair.quote if pair else None,
        "value": e.value,
        "message": e.message,
        "created_at": iso(e.created_at),
    }


def status_dict(s: ScrapeStatus, pair: Pair | None = None) -> dict:
    return {
        "pair_id": s.pair_id,
        "base": pair.base if pair else None,
        "quote": pair.quote if pair else None,
        "ok": s.ok,
        "message": s.message,
        "strategy": s.strategy,
        "url": s.url,
        "duration_ms": s.duration_ms,
        "has_image": s.image is not None,
        "updated_at": iso(s.updated_at),
    }

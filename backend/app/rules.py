"""Evaluación de las reglas de alerta."""
from datetime import datetime, timedelta

from .models import AlertRule

CONDITIONS = ("between", "outside", "above", "below")


def validate_rule(condition: str, min_value: float | None, max_value: float | None) -> str | None:
    """Devuelve un mensaje de error o None si la regla es válida."""
    if condition not in CONDITIONS:
        return f"Condición inválida: {condition}"
    if condition in ("between", "outside"):
        if min_value is None or max_value is None:
            return "Esta condición necesita valor mínimo y máximo"
        if min_value > max_value:
            return "El mínimo no puede ser mayor que el máximo"
    if condition == "above" and min_value is None:
        return "La condición 'mayor o igual' necesita el valor mínimo"
    if condition == "below" and max_value is None:
        return "La condición 'menor o igual' necesita el valor máximo"
    return None


def matches(rule: AlertRule, value: float) -> bool:
    c = rule.condition
    if c == "between":
        return rule.min_value <= value <= rule.max_value
    if c == "outside":
        return value < rule.min_value or value > rule.max_value
    if c == "above":
        return value >= rule.min_value
    if c == "below":
        return value <= rule.max_value
    return False


def describe(rule: AlertRule) -> str:
    c = rule.condition
    if c == "between":
        return f"entre {fmt(rule.min_value)} y {fmt(rule.max_value)}"
    if c == "outside":
        return f"fuera de {fmt(rule.min_value)} – {fmt(rule.max_value)}"
    if c == "above":
        return f"≥ {fmt(rule.min_value)}"
    if c == "below":
        return f"≤ {fmt(rule.max_value)}"
    return c


def fmt(v: float | None) -> str:
    if v is None:
        return "—"
    if abs(v) >= 100:
        return f"{v:,.2f}"
    return f"{v:,.6g}"


def should_fire(rule: AlertRule, value: float, now: datetime) -> bool:
    """Avisa cuando el valor ENTRA en la condición (no en cada lectura),
    respetando el tiempo de espera (cooldown) entre avisos.
    Actualiza rule.is_active como efecto secundario."""
    if not rule.enabled:
        rule.is_active = False
        return False
    hit = matches(rule, value)
    fire = False
    if hit and not rule.is_active:
        cooldown_ok = (
            rule.last_triggered_at is None
            or now - rule.last_triggered_at >= timedelta(minutes=rule.cooldown_minutes)
        )
        fire = cooldown_ok
    rule.is_active = hit
    if fire:
        rule.last_triggered_at = now
    return fire

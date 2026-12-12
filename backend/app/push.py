"""Notificaciones Web Push (estándar VAPID). Sólo notificaciones web."""
import base64
import json

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid01
from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import VAPID_PRIVATE_KEY, VAPID_PUBLIC_KEY, VAPID_SUBJECT
from .models import PushSubscription, Setting

_cache: dict[str, object] = {}


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _public_from_vapid(v: Vapid01) -> str:
    raw = v.public_key.public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    return _b64url(raw)


def _load_private(value: str) -> Vapid01:
    if "BEGIN" in value:
        return Vapid01.from_pem(value.encode())
    return Vapid01.from_string(value)


def ensure_vapid(session: Session) -> tuple[Vapid01, str]:
    """Devuelve (clave privada, clave pública en base64url).
    Prioridad: variables de entorno > base de datos > se generan nuevas."""
    if "vapid" in _cache:
        return _cache["vapid"], _cache["public"]  # type: ignore[return-value]

    if VAPID_PRIVATE_KEY:
        vapid = _load_private(VAPID_PRIVATE_KEY)
        public = VAPID_PUBLIC_KEY or _public_from_vapid(vapid)
    else:
        row = session.get(Setting, "vapid_private_pem")
        if row:
            vapid = Vapid01.from_pem(row.value.encode())
        else:
            vapid = Vapid01()
            vapid.generate_keys()
            session.add(Setting(key="vapid_private_pem", value=vapid.private_pem().decode()))
            try:
                session.commit()
                print("[push] claves VAPID generadas y guardadas en la base de datos")
            except IntegrityError:
                # Otro proceso (API o worker) las generó primero: usar esas.
                session.rollback()
                vapid = Vapid01.from_pem(session.get(Setting, "vapid_private_pem").value.encode())
        public = _public_from_vapid(vapid)

    _cache["vapid"] = vapid
    _cache["public"] = public
    return vapid, public


def send_to_all(session: Session, payload: dict) -> int:
    """Envía la notificación a todas las suscripciones. Devuelve cuántas se enviaron."""
    vapid, _ = ensure_vapid(session)
    subs = session.scalars(select(PushSubscription)).all()
    sent = 0
    for sub in subs:
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=json.dumps(payload),
                vapid_private_key=vapid,
                vapid_claims={"sub": VAPID_SUBJECT},
                ttl=3600,
            )
            sent += 1
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                # La suscripción ya no existe (el usuario la revocó o desinstaló la PWA).
                session.delete(sub)
                print(f"[push] suscripción expirada eliminada ({status})")
            else:
                print(f"[push] error enviando notificación: {exc}")
        except Exception as exc:  # noqa: BLE001
            print(f"[push] error inesperado: {exc}")
    session.commit()
    return sent

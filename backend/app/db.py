"""Conexión a la base de datos (SQLite en local, PostgreSQL en Docker)."""
import os
import time
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL


class Base(DeclarativeBase):
    pass


connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
    path = DATABASE_URL.split("///", 1)[-1]
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)

engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)

if DATABASE_URL.startswith("sqlite"):
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # borrado en cascada y escrituras concurrentes
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(retries: int = 30) -> None:
    """Crea las tablas; reintenta mientras la base de datos arranca (Docker)."""
    from . import models  # noqa: F401  registra los modelos

    for attempt in range(1, retries + 1):
        try:
            Base.metadata.create_all(engine)
            _migrate()
            return
        except DBAPIError as exc:  # BD arrancando o carrera al crear tablas
            if attempt == retries:
                raise
            print(f"[db] base de datos no disponible ({exc.__class__.__name__}), reintento {attempt}/{retries}")
            time.sleep(2)


def _migrate() -> None:
    """Migraciones mínimas para bases creadas con versiones anteriores."""
    if engine.dialect.name != "postgresql":
        return  # SQLite no impone el largo de VARCHAR
    from sqlalchemy import text

    with engine.begin() as conn:
        # Los códigos de OANDA pueden tener más de 3 caracteres (1INCH, AAVE…).
        conn.execute(text("ALTER TABLE pairs ALTER COLUMN base TYPE VARCHAR(12)"))
        conn.execute(text("ALTER TABLE pairs ALTER COLUMN quote TYPE VARCHAR(12)"))

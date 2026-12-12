"""Configuración del scraper (variables de entorno)."""
import os
from dataclasses import dataclass, field


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "si", "sí", "on")


@dataclass
class Config:
    # Navegador: en local se ve la ventana (HEADLESS=false); en Docker va headless.
    headless: bool = field(default_factory=lambda: _bool("HEADLESS", False))
    slow_mo_ms: int = field(default_factory=lambda: int(os.getenv("SLOW_MO_MS", "0")))
    # Idioma de la página de OANDA. En inglés los números vienen como 3,529.51 (sin ambigüedad).
    oanda_lang: str = field(default_factory=lambda: os.getenv("OANDA_LANG", "en"))
    user_agent: str = field(default_factory=lambda: os.getenv(
        "USER_AGENT",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    ))
    # Muestra en la página los pasos y resalta el elemento leído (útil para la demo).
    show_overlay: bool = field(default_factory=lambda: _bool("SHOW_OVERLAY", True))
    # Pausa (ms) para que se alcance a ver el resaltado en modo visible.
    highlight_pause_ms: int = field(default_factory=lambda: int(os.getenv("HIGHLIGHT_PAUSE_MS", "1500")))
    screenshots: bool = field(default_factory=lambda: _bool("SCREENSHOTS", True))
    screenshot_quality: int = field(default_factory=lambda: int(os.getenv("SCREENSHOT_QUALITY", "55")))
    # Si el sitio pide verificación anti-bots en modo visible, espera a que TÚ la resuelvas (segundos).
    manual_captcha_wait: int = field(default_factory=lambda: int(os.getenv("MANUAL_CAPTCHA_WAIT", "120")))

    # Ritmo de peticiones (para no saturar el sitio ni ser bloqueado).
    min_gap_seconds: float = field(default_factory=lambda: float(os.getenv("MIN_GAP_SECONDS", "8")))
    jitter_seconds: float = field(default_factory=lambda: float(os.getenv("JITTER_SECONDS", "5")))
    block_backoff_seconds: int = field(default_factory=lambda: int(os.getenv("BLOCK_BACKOFF_SECONDS", "300")))
    min_interval_seconds: int = field(default_factory=lambda: int(os.getenv("MIN_INTERVAL_SECONDS", "30")))
    # Cada cuántas horas se vuelve a leer el catálogo de monedas del desplegable de OANDA.
    currencies_refresh_hours: float = field(default_factory=lambda: float(os.getenv("CURRENCIES_REFRESH_HOURS", "24")))

    # Integración
    backend_url: str = field(default_factory=lambda: os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/"))
    rabbitmq_url: str = field(default_factory=lambda: os.getenv("RABBITMQ_URL", "amqp://monitor:monitor@localhost:5672/"))
    rates_queue: str = field(default_factory=lambda: os.getenv("RATES_QUEUE", "rates.raw"))
    commands_queue: str = field(default_factory=lambda: os.getenv("COMMANDS_QUEUE", "scrape.commands"))
    # Debe coincidir con el backend (los argumentos de una cola no pueden cambiar).
    queue_max_length: int = field(default_factory=lambda: int(os.getenv("QUEUE_MAX_LENGTH", "5000")))
    pairs_refresh_seconds: int = field(default_factory=lambda: int(os.getenv("PAIRS_REFRESH_SECONDS", "15")))
    # Pares a usar si el backend no responde (BASE:QUOTE:segundos).
    fallback_pairs: str = field(default_factory=lambda: os.getenv("PAIRS", "USD:COP:30"))
    captures_dir: str = field(default_factory=lambda: os.getenv("CAPTURES_DIR", "capturas"))

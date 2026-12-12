"""Piezas comunes del scraper: el resultado de una lectura y las utilidades visuales
(panel de pasos, resaltado del elemento leído y captura de pantalla)."""
import base64
from dataclasses import dataclass, field
from datetime import datetime, timezone

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Locator, Page

from .config import Config
from .overlay import HIGHLIGHT_JS, PANEL_JS


@dataclass
class ScrapeResult:
    base: str
    quote: str
    source: str = "oanda"
    ok: bool = False
    value: float | None = None
    strategy: str = ""
    raw_text: str = ""
    message: str = ""
    url: str = ""
    blocked: bool = False
    duration_ms: int = 0
    screenshot: bytes | None = None
    scraped_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    def rate_message(self) -> dict:
        return {
            "type": "rate",
            "base": self.base,
            "quote": self.quote,
            "value": self.value,
            "source": self.source,
            "strategy": self.strategy,
            "scraped_at": self.scraped_at,
        }

    def status_message(self) -> dict:
        return {
            "type": "status",
            "base": self.base,
            "quote": self.quote,
            "ok": self.ok,
            "message": self.message,
            "strategy": self.strategy,
            "url": self.url,
            "duration_ms": self.duration_ms,
            "screenshot_b64": base64.b64encode(self.screenshot).decode() if self.screenshot else None,
        }


class BaseScraper:
    source = "base"

    def __init__(self, page: Page, cfg: Config):
        self.page = page
        self.cfg = cfg
        self.steps: list[str] = []

    async def step(self, text: str, color: str | None = None) -> None:
        print(f"[scraper] {text}")
        self.steps.append(text)
        if not self.cfg.show_overlay:
            return
        try:
            await self.page.evaluate(PANEL_JS, {"steps": self.steps, "color": color})
        except PlaywrightError:
            pass  # la página está navegando; el panel se redibuja en el siguiente paso

    async def highlight(self, locator: Locator | None, label: str) -> None:
        if locator is None or not self.cfg.show_overlay:
            return
        try:
            await locator.evaluate(HIGHLIGHT_JS, label)
            if not self.cfg.headless and self.cfg.highlight_pause_ms > 0:
                await self.page.wait_for_timeout(self.cfg.highlight_pause_ms)
        except PlaywrightError:
            pass

    async def screenshot(self) -> bytes | None:
        if not self.cfg.screenshots:
            return None
        try:
            return await self.page.screenshot(type="jpeg", quality=self.cfg.screenshot_quality)
        except PlaywrightError:
            return None

    async def _visible(self, selector: str) -> bool:
        try:
            return await self.page.locator(selector).count() > 0
        except PlaywrightError:
            return False

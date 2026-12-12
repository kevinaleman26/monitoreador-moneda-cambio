"""Núcleo del proyecto: obtiene la tasa de cambio desde el conversor de OANDA.
https://www.oanda.com/currency-converter/

Flujo de una lectura:
  1. Abre https://www.oanda.com/currency-converter/en/?from=USD&to=COP&amount=1
  2. Si aparece el aviso de cookies y existe «Rechazar», lo usa (nunca acepta cookies no esenciales).
     Si aparece un reto anti-bots (Cloudflare, «Access denied»), se detiene: no lo evade.
  3. Espera a que el conversor (React + Material UI) calcule el valor.
  4. Extracción en cascada:
       a) value del 2.º  input[name=numberformat]  (campo de la moneda destino)
       b) tabla «Convert USD to COP»: fila «1 USD  3,529.510 COP»
       c) fila «Avg» de la tabla de compra/venta del día
  5. Resalta el elemento leído, toma la captura y devuelve el valor.

Catálogo de monedas: fetch_currencies() abre el desplegable de monedas del conversor y lee
todas sus opciones (código + nombre), para que la app ofrezca exactamente las mismas.

Nota: el conversor gratuito de OANDA muestra la tasa promedio diaria (OANDA Rates™),
por lo que el valor cambia poco o nada durante el día.
"""
import time

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

from .base import BaseScraper, ScrapeResult
from .parsing import find_oanda_average, find_oanda_table, parse_currency_option, parse_number

VALUE_READY_JS = """
() => {
  const i = document.querySelectorAll('input[name=numberformat]');
  return i.length > 1 && /\\d/.test(i[1].value);
}
"""


class OandaRateScraper(BaseScraper):
    source = "oanda"

    def url(self, base: str, quote: str) -> str:
        return (f"https://www.oanda.com/currency-converter/{self.cfg.oanda_lang}/"
                f"?from={base}&to={quote}&amount=1")

    # ------------------------------------------------------------------ obstáculos
    async def handle_consent(self) -> None:
        btn = self.page.locator("#onetrust-reject-all-handler")
        try:
            if await btn.count() and await btn.is_visible():
                await self.step("Aviso de cookies → 'Rechazar todo'")
                await btn.click(timeout=3000)
        except PlaywrightError:
            pass

    async def is_blocked(self) -> bool:
        try:
            title = (await self.page.title()).lower()
        except PlaywrightError:
            return False
        if any(k in title for k in ("just a moment", "access denied", "attention required")):
            return True
        return await self._visible("#challenge-form, iframe[src*='challenges.cloudflare.com'], iframe[src*='captcha']")

    async def wait_manual_captcha(self) -> bool:
        """Solo en modo visible: deja que la persona resuelva la verificación en la ventana."""
        if self.cfg.headless or self.cfg.manual_captcha_wait <= 0:
            return False
        await self.step(f"OANDA pide verificación. Resuélvela TÚ en esta ventana (espero {self.cfg.manual_captcha_wait}s)", "#fbbf24")
        deadline = time.time() + self.cfg.manual_captcha_wait
        while time.time() < deadline:
            await self.page.wait_for_timeout(2000)
            if not await self.is_blocked():
                return True
        return False

    async def open(self, base: str, quote: str) -> bool:
        """Abre el conversor del par. Devuelve False si el sitio bloqueó el acceso."""
        await self.page.goto(self.url(base, quote), wait_until="domcontentloaded", timeout=45000)
        await self.handle_consent()
        return not (await self.is_blocked() and not await self.wait_manual_captcha())

    # ------------------------------------------------------------------ extracción
    async def _from_quote_input(self, base: str, quote: str):
        inputs = self.page.locator("input[name=numberformat]")
        if await inputs.count() < 2:
            return None
        amount = parse_number(await inputs.nth(0).input_value(timeout=3000))
        loc = inputs.nth(1)
        raw = await loc.input_value(timeout=3000)
        value = parse_number(raw)
        if not value:
            return None
        if amount and abs(amount - 1) > 1e-9:
            value = value / amount
        return value, raw, loc

    async def _from_table(self, base: str, quote: str):
        text = await self.page.inner_text("body", timeout=5000)
        found = find_oanda_table(text, base, quote)
        if not found:
            return None
        value, raw = found
        loc = self.page.get_by_text(raw, exact=False).first
        return value, raw, (loc if await loc.count() else None)

    async def _from_average(self, base: str, quote: str):
        text = await self.page.inner_text("body", timeout=5000)
        found = find_oanda_average(text)
        if not found:
            return None
        value, raw = found
        loc = self.page.get_by_text(raw, exact=False).first
        return value, raw, (loc if await loc.count() else None)

    async def extract(self, base: str, quote: str):
        strategies = [
            ("input del conversor (numberformat)", lambda: self._from_quote_input(base, quote)),
            ("tabla «1 BASE = … QUOTE»", lambda: self._from_table(base, quote)),
            ("promedio diario (Avg)", lambda: self._from_average(base, quote)),
        ]
        for name, fn in strategies:
            await self.step(f"Estrategia: {name}")
            try:
                found = await fn()
            except PlaywrightError as exc:
                print(f"[scraper]   falló {name}: {exc.__class__.__name__}")
                found = None
            if found:
                value, raw, loc = found
                return name, value, raw, loc
        return None

    # ------------------------------------------------------------------ flujo completo
    async def scrape(self, base: str, quote: str) -> ScrapeResult:
        t0 = time.perf_counter()
        self.steps = []
        result = ScrapeResult(base=base, quote=quote, source=self.source)
        try:
            await self.step(f"Abriendo OANDA: 1 {base} → {quote}")
            if not await self.open(base, quote):
                result.blocked = True
                result.message = "OANDA bloqueó temporalmente el acceso (reto anti-bots). Se reintentará más tarde."
                await self.step(result.message, "#f87171")
                return result

            await self.step("Esperando a que el conversor calcule el valor")
            try:
                await self.page.wait_for_function(VALUE_READY_JS, timeout=20000)
            except PlaywrightTimeout:
                pass

            found = await self.extract(base, quote)
            if not found:
                result.message = "No se encontró el valor en el conversor de OANDA"
                await self.step(result.message, "#f87171")
                return result

            strategy, value, raw, loc = found
            result.ok, result.value, result.strategy, result.raw_text = True, value, strategy, str(raw)
            result.message = f"1 {base} = {value:,.6g} {quote}"
            await self.step(f"✔ {result.message}  ({strategy})", "#4ade80")
            await self.highlight(loc, f"{base}→{quote}: {value:,.4f}")
            return result
        except PlaywrightError as exc:
            result.message = f"Error del navegador: {exc}".split("\n")[0][:300]
            return result
        finally:
            result.url = self.page.url if not self.page.is_closed() else ""
            result.screenshot = await self.screenshot() if not self.page.is_closed() else None
            result.duration_ms = int((time.perf_counter() - t0) * 1000)

    # ------------------------------------------------------------------ catálogo de monedas
    async def fetch_currencies(self) -> list[dict]:
        """Lee las opciones del desplegable «moneda destino» del conversor (el mismo catálogo que el de origen)."""
        await self.step("Leyendo el catálogo de monedas de OANDA")
        if not await self.open("USD", "COP"):
            return []
        field = self.page.locator("#quoteCurrency_currency_autocomplete")
        await field.wait_for(state="visible", timeout=20000)
        toggle = self.page.locator(
            "#quoteCurrency_currency_autocomplete ~ * .MuiAutocomplete-popupIndicator, "
            ".MuiAutocomplete-root:has(#quoteCurrency_currency_autocomplete) .MuiAutocomplete-popupIndicator"
        ).first
        if await toggle.count():
            await toggle.click()
        else:
            await field.click()
        await self.page.locator("[role=option]").first.wait_for(timeout=10000)
        texts = await self.page.locator("[role=option]").all_inner_texts()
        await self.page.keyboard.press("Escape")

        seen: dict[str, str] = {}
        for t in texts:
            parsed = parse_currency_option(t)
            if parsed and parsed[0] not in seen:   # las primeras opciones («Recent») se repiten
                seen[parsed[0]] = parsed[1]
        items = [{"code": c, "name": n} for c, n in sorted(seen.items())]
        await self.step(f"✔ Catálogo: {len(items)} monedas", "#4ade80")
        return items

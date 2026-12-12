"""Conversión de los textos de OANDA a datos.

OANDA formatea los números según el idioma de la página:
    en:  3,529.51      es:  3529,51  /  3.529.510
El scraper pide la página en inglés, pero el parser acepta cualquiera de los dos.
"""
import re

_NUM_CHARS = re.compile(r"[^\d.,]")
CODE_RE = re.compile(r"^[A-Z0-9]{2,12}$")


def parse_number(text: str) -> float | None:
    """Convierte '3,529.51', '3.529,51', '3 529,51', '0.000283' ... a float."""
    if text is None:
        return None
    s = _NUM_CHARS.sub("", str(text).replace(" ", "").replace(" ", ""))
    s = s.strip(".,")
    if not s or not any(ch.isdigit() for ch in s):
        return None

    has_dot, has_comma = "." in s, "," in s
    if has_dot and has_comma:
        # El separador que aparece de último es el decimal.
        if s.rfind(".") > s.rfind(","):
            s = s.replace(",", "")
        else:
            s = s.replace(".", "").replace(",", ".")
    elif has_comma:
        parts = s.split(",")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and parts[0] != "0"):
            s = s.replace(",", "")          # 1,234 / 1,234,567 -> miles
        else:
            s = s.replace(",", ".")         # 0,85 / 3529,51    -> decimal
    elif has_dot:
        parts = s.split(".")
        if len(parts) > 2:
            s = s.replace(".", "")          # 1.234.567 -> miles
        # un solo punto: decimal (formato en inglés, que es el que pedimos)
    try:
        value = float(s)
    except ValueError:
        return None
    return value if value > 0 else None


def find_oanda_table(text: str, base: str, quote: str) -> tuple[float, str] | None:
    """Fila «1 USD  3,529.510 COP» de la tabla de conversión de OANDA."""
    m = re.search(rf"(?m)^\s*1\s+{re.escape(base)}\s*\n?\s*([\d][\d.,]*)\s+{re.escape(quote)}\b", text)
    if not m:
        return None
    value = parse_number(m.group(1))
    return (value, m.group(1)) if value else None


def find_oanda_average(text: str) -> tuple[float, str] | None:
    """Primer número de la fila «Avg» / «Media» (promedio diario de compra, Bid)."""
    m = re.search(r"\b(?:Average|Avg|Media)\b\.?\s+([\d][\d.,]*)", text)
    if not m:
        return None
    value = parse_number(m.group(1))
    return (value, m.group(1)) if value else None


def parse_currency_option(text: str) -> tuple[str, str] | None:
    """Opción del desplegable de OANDA: ' COP Colombian Peso' -> ('COP', 'Colombian Peso')."""
    parts = " ".join(str(text).split()).split(" ", 1)
    if not parts or not CODE_RE.match(parts[0]):
        return None
    code = parts[0]
    name = parts[1].strip() if len(parts) > 1 else code
    return code, name

"""
The DIF data display, the part Python needs: numbers written exactly as `money`, `signed` and `pct` write them in
assets/display/dif-display.js, and the stylesheet, script and fonts a page embeds so it opens with no network.

The page's sentences are written here and its charts are drawn by the script, so both must print a number the same
way. tests/formats.json holds them to the same answers. The display files, and the decision row
in dif-decisions.css and .js, are shared with Report Builder: change every copy together.
"""
import base64
import math
import os
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
SYMBOLS = {"USD": "$", "CAD": "CA$", "EUR": "€", "GBP": "£", "AUD": "A$"}
MINUS = "−"


def symbol(currency: Optional[str]) -> str:
    return SYMBOLS.get(currency or "USD", f"{currency} ")


def fixed(value: float, places: int) -> str:
    """Half up from the decimal the float stands for (9 places), as dif-display.js's fx: 1.035 is stored as 1.03499...,
    and reads $1.04, not the $1.03 rounding its binary value gives."""
    return format(Decimal(repr(round(value, 9))).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP), "f")


def _number(value: Optional[float]) -> float:
    value = float(value or 0)
    return 0.0 if math.isnan(value) else value


def money(value: Optional[float], sym: str = "$", exact: bool = False) -> str:
    value = _number(value)
    size, sign = abs(value), MINUS if value < 0 else ""
    if size >= 1e6:
        return f"{sign}{sym}{fixed(size / 1e6, 1 if size >= 1e7 else 2)}M"
    if size >= 1000:
        return f"{sign}{sym}{int(fixed(size, 0)):,}"
    if size >= 0.01 or size == 0:
        return f"{sign}{sym}{fixed(size, 2)}"
    if not exact:
        return f"<{sym}0.01"
    return f"{sign}{sym}{fixed(size, min(12, 1 - math.floor(math.log10(size)))).rstrip('0')}"


def signed(value: Optional[float], sym: str = "$") -> str:
    value = _number(value)
    if abs(value) < 0.005:
        return "flat"
    return ("+" if value > 0 else MINUS) + money(abs(value), sym)


def pct(now: Optional[float], before: Optional[float]) -> str:
    now, before = _number(now), _number(before)
    if not before:
        return "new" if now else "—"
    change = (now - before) / abs(before) * 100
    size = abs(change)
    if size < 0.5:
        return "flat"
    return ("+" if change > 0 else MINUS) + (fixed(size, 0) if size >= 10 else fixed(size, 1)) + "%"


def read_asset(*parts: str) -> str:
    with open(os.path.join(ASSETS, *parts), encoding="utf-8") as fh:
        return fh.read()


def _font(name: str) -> str:
    with open(os.path.join(ASSETS, "fonts", name), "rb") as fh:
        return base64.b64encode(fh.read()).decode("ascii")


def stylesheet() -> str:
    faces = (("DM Sans", "dm-sans.woff2", "400 700"), ("Newsreader", "newsreader.woff2", "400 500"),
             ("JetBrains Mono", "jetbrains-mono.woff2", "400 500"))
    fonts = "".join(f"@font-face{{font-family:'{family}';font-weight:{weight};font-style:normal;font-display:swap;"
                    f"src:url(data:font/woff2;base64,{_font(file)}) format('woff2')}}" for family, file, weight in faces)
    return fonts + read_asset("display", "dif-display.css") + read_asset("display", "dif-decisions.css")


def script() -> str:
    """The display, then the decision row, which is shared on its own so Report Builder and Core can carry it too."""
    return read_asset("display", "dif-display.js") + "\n" + read_asset("display", "dif-decisions.js")

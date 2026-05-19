"""Shared formatting helpers used by both PDF and Excel exporters."""
from __future__ import annotations

from datetime import date

BRAND_PRIMARY = "#0b1e33"      # Sage Pro navy
BRAND_ACCENT  = "#16a34a"      # green
BRAND_GREY    = "#f7f8fa"


def fmt_money(amount, currency: str = "USD") -> str:
    sym = {"USD": "$", "NGN": "₦", "GBP": "£", "EUR": "€"}.get(currency, currency)
    try:
        return f"{sym}{float(amount):,.2f}"
    except (TypeError, ValueError):
        return f"{sym}0.00"


def fmt_period(start: date, end: date) -> str:
    if start == end:
        return f"as at {end:%d %b %Y}"
    return f"for the period {start:%d %b %Y} to {end:%d %b %Y}"


def safe_name(name: str) -> str:
    """Sanitize for filenames."""
    return "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in name).strip("_")

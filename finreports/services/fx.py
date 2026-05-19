"""Currency conversion and formatting helpers."""
from __future__ import annotations

from typing import Any

# Rates here are USD-base; load from `exchange_rates` table when available.
DEFAULT_RATES: dict[str, float] = {
    "USD": 1.00,
    "NGN": 1538.0,
    "GBP": 0.79,
    "EUR": 0.92,
    "ZAR": 18.40,
    "GHS": 14.20,
    "KES": 129.0,
    "CAD": 1.36,
}

SYMBOLS: dict[str, str] = {
    "USD": "$",
    "NGN": "₦",
    "GBP": "£",
    "EUR": "€",
    "ZAR": "R",
    "GHS": "₵",
    "KES": "KSh",
    "CAD": "C$",
}


def symbol(code: str) -> str:
    return SYMBOLS.get(code, code or "")


def active_currency(request) -> str:
    """Return the active display currency for the request."""
    return request.COOKIES.get("aetheryon_currency", "NGN")


def convert(amount: Any, currency: str, rates: dict[str, float] | None = None) -> float:
    """Convert a USD-denominated amount to `currency`. Safe against bad input."""
    rates = rates or DEFAULT_RATES
    try:
        amt = float(amount)
    except (TypeError, ValueError):
        return 0.0
    return amt * rates.get(currency, 1.0)


def fmt(amount: Any, currency: str = "USD") -> str:
    """Format an amount as e.g. ``$1,234.56``."""
    try:
        val = float(amount)
    except (TypeError, ValueError):
        return str(amount or "")
    return f"{symbol(currency)}{val:,.2f}"


def fmt_for(amount: Any, request) -> str:
    """Convert from USD to the request's active currency and format."""
    curr = active_currency(request)
    return fmt(convert(amount, curr), curr)

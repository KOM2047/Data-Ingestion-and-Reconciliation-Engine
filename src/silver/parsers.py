"""Exact Decimal currency/percentage parsers and multi-format date normalizer."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_NUMERIC_PATTERN = re.compile(r"^[+-]?\d+(?:\.\d+)?$")
_TWO_DP = Decimal("0.01")
_FOUR_DP = Decimal("0.0001")

_DATE_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%d/%m/%Y",
    "%d-%b-%Y",
    "%d-%B-%Y",
    "%b %d, %Y",
    "%B %d, %Y",
)


def parse_currency_strict(raw: str | Decimal | int | None) -> Decimal:
    """Parse a raw currency string into an exact 2-decimal-place Decimal.

    Supports currency symbols ($, €, £), thousand separators, whitespace,
    leading +/- signs, and accounting parentheses e.g. '($1,250.00)' -> Decimal('-1250.00').
    Raises ValueError if the input is blank or unparseable.
    """
    if raw is None:
        raise ValueError("Currency value is null")
    if isinstance(raw, Decimal):
        return raw.quantize(_TWO_DP, rounding=ROUND_HALF_UP)
    if isinstance(raw, int):
        return Decimal(raw).quantize(_TWO_DP, rounding=ROUND_HALF_UP)

    text = str(raw).strip()
    if not text:
        raise ValueError("Currency value is empty")

    is_negative = False
    if text.startswith("(") and text.endswith(")"):
        is_negative = True
        text = text[1:-1].strip()

    # Remove currency symbols, commas, and spaces
    cleaned = re.sub(r"[$€£,\s]", "", text)
    if not _NUMERIC_PATTERN.match(cleaned):
        raise ValueError(f"Unparseable currency string: {raw!r}")

    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal value: {raw!r}") from exc

    if is_negative:
        value = -abs(value)

    return value.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def parse_currency_safe(raw: str | Decimal | int | None) -> Decimal:
    """Parse a currency string, returning Decimal('0.00') for unparseable/blank values.

    Matches the SQL parse_currency macro so Bronze and Quarantine totals reconcile exactly.
    """
    try:
        return parse_currency_strict(raw)
    except ValueError:
        return Decimal("0.00")


def parse_percentage(raw: str | Decimal | None) -> Decimal:
    """Parse a percentage string (e.g. '3.00%' -> Decimal('0.0300'))."""
    if raw is None:
        raise ValueError("Percentage value is null")
    if isinstance(raw, Decimal):
        return raw.quantize(_FOUR_DP, rounding=ROUND_HALF_UP)

    text = str(raw).strip()
    if not text:
        raise ValueError("Percentage value is empty")

    is_pct = text.endswith("%")
    cleaned = text.rstrip("%").strip()
    if not _NUMERIC_PATTERN.match(cleaned):
        raise ValueError(f"Unparseable percentage string: {raw!r}")

    value = Decimal(cleaned)
    if is_pct:
        value = value / Decimal("100")
    return value.quantize(_FOUR_DP, rounding=ROUND_HALF_UP)


def parse_date(raw: str | date | datetime | None) -> date:
    """Normalize heterogeneous date strings into a standard datetime.date."""
    if raw is None:
        raise ValueError("Date value is null")
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw

    text = str(raw).strip()
    if not text:
        raise ValueError("Date value is empty")

    # Strip trailing time component if present (e.g. '2026-01-15 00:00:00')
    if " " in text and len(text.split(" ")[0]) == 10 and text[4] in ("-", "/"):
        text = text.split(" ")[0]

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    raise ValueError(f"Unparseable date string: {raw!r}")

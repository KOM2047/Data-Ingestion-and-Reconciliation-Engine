"""Unit tests for exact Decimal currency/percentage parsers and date normalizer."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from src.silver.parsers import (
    parse_currency_safe,
    parse_currency_strict,
    parse_date,
    parse_percentage,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("$1,250.00", Decimal("1250.00")),
        ("  $2,450.50 ", Decimal("2450.50")),
        ("890.5", Decimal("890.50")),
        ("3200", Decimal("3200.00")),
        ("€1,000.25", Decimal("1000.25")),
        ("-$450.00", Decimal("-450.00")),
        ("($200.00)", Decimal("-200.00")),
        ("( $1,500.75 )", Decimal("-1500.75")),
    ],
)
def test_parse_currency_strict_valid(raw: str, expected: Decimal) -> None:
    result = parse_currency_strict(raw)
    assert isinstance(result, Decimal)
    assert result == expected


@pytest.mark.parametrize("raw", ["", "   ", "N/A", "TBD", "$abc", None])
def test_parse_currency_strict_invalid_and_safe_zero(raw: str | None) -> None:
    with pytest.raises(ValueError):
        parse_currency_strict(raw)
    assert parse_currency_safe(raw) == Decimal("0.00")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-01-01", date(2026, 1, 1)),
        ("2026/02/15", date(2026, 2, 15)),
        ("03/20/2026", date(2026, 3, 20)),
        ("15/03/2026", date(2026, 3, 15)),
        ("01-Mar-2026", date(2026, 3, 1)),
        ("2026-01-15 00:00:00", date(2026, 1, 15)),
    ],
)
def test_parse_date_formats(raw: str, expected: date) -> None:
    assert parse_date(raw) == expected


def test_parse_date_invalid() -> None:
    with pytest.raises(ValueError):
        parse_date("not-a-date")


def test_parse_percentage() -> None:
    assert parse_percentage("3.00%") == Decimal("0.0300")
    assert parse_percentage("2.75%") == Decimal("0.0275")
    assert parse_percentage("0.0350") == Decimal("0.0350")

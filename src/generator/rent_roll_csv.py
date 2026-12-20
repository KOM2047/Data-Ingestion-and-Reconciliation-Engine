"""Synthetic messy PMS Rent Roll CSV generator."""

from __future__ import annotations

import csv
import random
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.generator.master_data import TENANTS

HEADERS = [
    "property_id",
    "unit_number",
    "tenant_id",
    "tenant_name",
    "charge_date",
    "charge_category",
    "amount",
]


def _format_messy_date(d: date, rng: random.Random) -> str:
    """Render a date in one of several realistic messy formats."""
    fmt = rng.choice(["iso", "us_slash", "mon_dash", "iso_slash", "eu_slash"])
    if fmt == "iso":
        return d.strftime("%Y-%m-%d")
    if fmt == "us_slash":
        return d.strftime("%m/%d/%Y")
    if fmt == "mon_dash":
        return d.strftime("%d-%b-%Y")
    if fmt == "iso_slash":
        return d.strftime("%Y/%m/%d")
    # Unambiguous DD/MM/YYYY only when day > 12, otherwise fall back to DD-Mon-YYYY
    if d.day > 12:
        return d.strftime("%d/%m/%Y")
    return d.strftime("%d-%b-%Y")


def _format_messy_currency(amount: Decimal, rng: random.Random) -> str:
    """Render a positive Decimal amount with varied real-world formatting."""
    style = rng.choice(["dollar_comma", "plain", "padded_dollar", "dollar_plain"])
    if style == "dollar_comma":
        return f"${amount:,.2f}"
    if style == "plain":
        return f"{amount:.2f}"
    if style == "padded_dollar":
        return f"  ${amount:,.2f} "
    return f"${amount:.2f}"


def generate_rent_roll_csv(output_dir: Path, seed: int = 42) -> Path:
    """Generate a deterministic messy Q1 2026 PMS rent roll CSV."""
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "pms_rent_roll_2026_q1.csv"
    rng = random.Random(seed)

    rows: list[dict[str, str]] = []
    billing_dates = [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    ancillary_dates = [date(2026, 1, 15), date(2026, 2, 18), date(2026, 3, 20)]

    # 1. Valid monthly base rent charges (45 rows)
    for month_idx, charge_dt in enumerate(billing_dates):
        for tenant in TENANTS:
            rows.append(
                {
                    "property_id": tenant.property_id,
                    "unit_number": tenant.unit_number,
                    "tenant_id": tenant.tenant_id,
                    "tenant_name": tenant.tenant_name,
                    "charge_date": _format_messy_date(charge_dt, rng),
                    "charge_category": "Base Rent",
                    "amount": _format_messy_currency(tenant.monthly_base_rent, rng),
                }
            )
            # Add ancillary charges for every 3rd tenant each month (15 rows)
            if (int(tenant.tenant_id.split("-")[1]) + month_idx) % 3 == 0:
                ancillary_category = rng.choice(["Parking Fee", "CAM Recovery", "Pet Fee"])
                ancillary_amt = Decimal(rng.choice(["125.00", "250.00", "375.50", "95.00"]))
                rows.append(
                    {
                        "property_id": tenant.property_id,
                        "unit_number": tenant.unit_number,
                        "tenant_id": tenant.tenant_id,
                        "tenant_name": tenant.tenant_name,
                        "charge_date": _format_messy_date(ancillary_dates[month_idx], rng),
                        "charge_category": ancillary_category,
                        "amount": _format_messy_currency(ancillary_amt, rng),
                    }
                )

    # 2. Inject intentional anomalies for quarantine & reconciliation testing
    # Exact duplicates (2 rows -> DUPLICATE_RECORD)
    rows.append(dict(rows[0]))
    rows.append(dict(rows[12]))

    # Missing tenant_id (2 rows -> MISSING_TENANT_ID)
    rows.append(
        {
            "property_id": "PROP-101",
            "unit_number": "09D",
            "tenant_id": "",
            "tenant_name": "Unassigned Walk-In",
            "charge_date": "15/03/2026",
            "charge_category": "Parking Fee",
            "amount": "$150.00",
        }
    )
    rows.append(
        {
            "property_id": "PROP-104",
            "unit_number": "204",
            "tenant_id": "   ",
            "tenant_name": "Unknown Occupant",
            "charge_date": "2026-02-14",
            "charge_category": "Base Rent",
            "amount": "$2,800.00",
        }
    )

    # Negative / accounting-parentheses amounts (2 rows -> INVALID_AMOUNT)
    rows.append(
        {
            "property_id": "PROP-102",
            "unit_number": "R-101",
            "tenant_id": "TEN-1004",
            "tenant_name": "Blue Bottle Roasters LLC",
            "charge_date": "02/20/2026",
            "charge_category": "Base Rent",
            "amount": "-$450.00",
        }
    )
    rows.append(
        {
            "property_id": "PROP-105",
            "unit_number": "STE-400",
            "tenant_id": "TEN-1013",
            "tenant_name": "Vanguard Advisory LLP",
            "charge_date": "2026-03-10",
            "charge_category": "CAM Recovery",
            "amount": "($200.00)",
        }
    )

    # Unknown property code (1 row -> UNKNOWN_PROPERTY)
    rows.append(
        {
            "property_id": "PROP-999",
            "unit_number": "99Z",
            "tenant_id": "TEN-1001",
            "tenant_name": "Elena Rostova",
            "charge_date": "2026-03-01",
            "charge_category": "Base Rent",
            "amount": "$1,950.00",
        }
    )

    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)

    return output_path

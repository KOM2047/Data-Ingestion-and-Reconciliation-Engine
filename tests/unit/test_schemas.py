"""Unit tests for Silver Pydantic v2 schemas and quarantine error-code classification."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from src.silver.schemas import (
    ExpenseRecord,
    InvoiceLineRecord,
    LeaseScheduleRecord,
    RentRollRecord,
    classify_expense_non_data_row,
    extract_error_code_and_message,
)


def test_rent_roll_valid_and_normalization() -> None:
    rec = RentRollRecord.model_validate(
        {
            "property_id": "PROP-101",
            "unit_number": "12A",
            "tenant_id": "TEN-1001",
            "tenant_name": "Elena Rostova",
            "charge_date": "15/03/2026",
            "charge_category": "Base Rent",
            "amount": "  $2,450.00 ",
        }
    )
    assert rec.charge_date == date(2026, 3, 15)
    assert rec.amount == Decimal("2450.00")


@pytest.mark.parametrize(
    ("overrides", "expected_code"),
    [
        ({"tenant_id": "   "}, "MISSING_TENANT_ID"),
        ({"property_id": "PROP-999"}, "UNKNOWN_PROPERTY"),
        ({"amount": "-$450.00"}, "INVALID_AMOUNT"),
        ({"amount": "($200.00)"}, "INVALID_AMOUNT"),
        ({"charge_date": "bad-date"}, "INVALID_DATE"),
    ],
)
def test_rent_roll_business_rule_error_codes(
    overrides: dict[str, str], expected_code: str
) -> None:
    payload = {
        "property_id": "PROP-101",
        "unit_number": "12A",
        "tenant_id": "TEN-1001",
        "tenant_name": "Elena Rostova",
        "charge_date": "2026-01-01",
        "charge_category": "Base Rent",
        "amount": "$2,450.00",
        **overrides,
    }
    with pytest.raises(ValidationError) as exc_info:
        RentRollRecord.model_validate(payload)
    code, _ = extract_error_code_and_message(exc_info.value)
    assert code == expected_code


def test_classify_expense_subtotals_and_notes() -> None:
    subtotal = classify_expense_non_data_row(
        {"property_id": "SUBTOTAL", "description": "Jan Subtotal", "amount": "$10,000.00"}
    )
    assert subtotal is not None
    assert subtotal[0] == "EMBEDDED_SUBTOTAL"

    note = classify_expense_non_data_row(
        {"property_id": "NOTE:", "description": "Pending CFO sign-off", "amount": "N/A"}
    )
    assert note is not None
    assert note[0] == "TRAILING_NOTE"

    normal = classify_expense_non_data_row(
        {"property_id": "PROP-101", "description": "HVAC repair", "amount": "$500.00"}
    )
    assert normal is None


def test_expense_and_invoice_records_valid() -> None:
    exp = ExpenseRecord.model_validate(
        {
            "property_id": "PROP-102",
            "vendor_name": "Apex HVAC Services",
            "expense_date": "02/10/2026",
            "category": "Repairs & Maintenance",
            "description": "Filter swap",
            "amount": "$1,120.50",
        }
    )
    assert exp.amount == Decimal("1120.50")

    inv = InvoiceLineRecord.model_validate(
        {
            "invoice_number": "INV-2026-001",
            "property_id": "PROP-101",
            "vendor_name": "Apex HVAC Services",
            "invoice_date": "2026-01-22",
            "category": "Repairs & Maintenance",
            "line_description": "Compressor",
            "line_amount": "$2,850.00",
            "header_total": "$4,250.00",
        }
    )
    assert inv.line_amount == Decimal("2850.00")


def test_lease_schedule_invalid_dates() -> None:
    with pytest.raises(ValidationError) as exc_info:
        LeaseScheduleRecord.model_validate(
            {
                "tenant_id": "TEN-1001",
                "tenant_name": "Elena Rostova",
                "property_id": "PROP-101",
                "unit_number": "12A",
                "lease_start_date": "2026-06-01",
                "lease_end_date": "2025-05-31",
                "monthly_base_rent": "$2,450.00",
                "escalation_rate": "3.00%",
            }
        )
    code, _ = extract_error_code_and_message(exc_info.value)
    assert code == "INVALID_LEASE_DATES"

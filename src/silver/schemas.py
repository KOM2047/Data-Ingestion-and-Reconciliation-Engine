"""Strict Pydantic v2 schemas and domain business-rule validators for Silver staging."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator
from pydantic_core import PydanticCustomError

from src.generator.master_data import VALID_PROPERTY_IDS
from src.silver.parsers import parse_currency_strict, parse_date, parse_percentage

_SUBTOTAL_PREFIXES = ("SUBTOTAL", "TOTAL", "GRAND TOTAL")
_NOTE_PREFIXES = ("NOTE", "NOTES")


def classify_expense_non_data_row(payload: dict[str, Any]) -> tuple[str, str] | None:
    """Detect embedded Excel subtotal/total rows or trailing note rows before schema validation."""
    prop_raw = str(payload.get("property_id") or "").strip().upper()
    desc_raw = str(payload.get("description") or "").strip()

    if any(prop_raw.startswith(prefix) for prefix in _SUBTOTAL_PREFIXES):
        return (
            "EMBEDDED_SUBTOTAL",
            f"Embedded Excel subtotal/total row excluded from staging: {prop_raw} ({desc_raw})",
        )
    if any(prop_raw.startswith(prefix) for prefix in _NOTE_PREFIXES):
        return (
            "TRAILING_NOTE",
            f"Trailing Excel note row excluded from staging: {desc_raw or prop_raw}",
        )
    return None


def extract_error_code_and_message(exc: ValidationError) -> tuple[str, str]:
    """Extract the primary structured error_code and human-readable message from Pydantic."""
    errors = exc.errors()
    if not errors:
        return "VALIDATION_ERROR", str(exc)

    first = errors[0]
    err_type = str(first.get("type", "VALIDATION_ERROR"))
    # Custom business rule codes are uppercase (e.g. MISSING_TENANT_ID, INVALID_AMOUNT)
    error_code = err_type if err_type.isupper() else "VALIDATION_ERROR"
    loc = ".".join(str(part) for part in first.get("loc", ()))
    msg = str(first.get("msg", "Validation failed"))
    full_msg = f"{loc}: {msg}" if loc else msg
    return error_code, full_msg


def _validate_property_id(value: Any) -> str:
    prop = str(value or "").strip().upper()
    if prop not in VALID_PROPERTY_IDS:
        raise PydanticCustomError(
            "UNKNOWN_PROPERTY",
            "Property ID '{prop}' is not in the master property registry",
            {"prop": prop},
        )
    return prop


def _validate_positive_currency(value: Any, field_label: str) -> Decimal:
    try:
        amount = parse_currency_strict(value)
    except ValueError as exc:
        raise PydanticCustomError(
            "INVALID_AMOUNT",
            "{field} could not be parsed as currency: {detail}",
            {"field": field_label, "detail": str(exc)},
        ) from exc

    if amount <= Decimal("0.00"):
        raise PydanticCustomError(
            "INVALID_AMOUNT",
            "{field} must be strictly positive, got {amount}",
            {"field": field_label, "amount": str(amount)},
        )
    return amount


def _validate_date_field(value: Any, field_label: str) -> date:
    try:
        return parse_date(value)
    except ValueError as exc:
        raise PydanticCustomError(
            "INVALID_DATE",
            "{field} could not be parsed as a valid date: {detail}",
            {"field": field_label, "detail": str(exc)},
        ) from exc


class RentRollRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    property_id: str
    unit_number: str
    tenant_id: str
    tenant_name: str
    charge_date: date
    charge_category: str
    amount: Decimal

    @field_validator("property_id", mode="before")
    @classmethod
    def check_property(cls, v: Any) -> str:
        return _validate_property_id(v)

    @field_validator("tenant_id", mode="before")
    @classmethod
    def check_tenant_id(cls, v: Any) -> str:
        text = str(v or "").strip()
        if not text:
            raise PydanticCustomError("MISSING_TENANT_ID", "tenant_id is blank or missing")
        return text

    @field_validator("unit_number", "tenant_name", "charge_category", mode="before")
    @classmethod
    def check_non_empty_str(cls, v: Any) -> str:
        text = str(v or "").strip()
        if not text:
            raise PydanticCustomError("MISSING_REQUIRED_FIELD", "Required text field is blank")
        return text

    @field_validator("charge_date", mode="before")
    @classmethod
    def check_charge_date(cls, v: Any) -> date:
        return _validate_date_field(v, "charge_date")

    @field_validator("amount", mode="before")
    @classmethod
    def check_amount(cls, v: Any) -> Decimal:
        return _validate_positive_currency(v, "amount")

    def dedupe_key(self) -> tuple[str, str, str, date, str, Decimal]:
        """Natural business key used to detect duplicate rent roll charges."""
        return (
            self.property_id,
            self.unit_number,
            self.tenant_id,
            self.charge_date,
            self.charge_category,
            self.amount,
        )


class ExpenseRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    property_id: str
    vendor_name: str
    expense_date: date
    category: str
    description: str
    amount: Decimal

    @field_validator("property_id", mode="before")
    @classmethod
    def check_property(cls, v: Any) -> str:
        return _validate_property_id(v)

    @field_validator("vendor_name", "category", mode="before")
    @classmethod
    def check_required_str(cls, v: Any) -> str:
        text = str(v or "").strip()
        if not text:
            raise PydanticCustomError("MISSING_REQUIRED_FIELD", "Required text field is blank")
        return text

    @field_validator("description", mode="before")
    @classmethod
    def clean_description(cls, v: Any) -> str:
        return str(v or "").strip()

    @field_validator("expense_date", mode="before")
    @classmethod
    def check_expense_date(cls, v: Any) -> date:
        return _validate_date_field(v, "expense_date")

    @field_validator("amount", mode="before")
    @classmethod
    def check_amount(cls, v: Any) -> Decimal:
        return _validate_positive_currency(v, "amount")


class InvoiceLineRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    invoice_number: str
    property_id: str
    vendor_name: str
    invoice_date: date
    category: str
    line_description: str
    line_amount: Decimal
    header_total: Decimal

    @field_validator("property_id", mode="before")
    @classmethod
    def check_property(cls, v: Any) -> str:
        return _validate_property_id(v)

    @field_validator("invoice_number", "vendor_name", "category", "line_description", mode="before")
    @classmethod
    def check_required_str(cls, v: Any) -> str:
        text = str(v or "").strip()
        if not text:
            raise PydanticCustomError("MISSING_REQUIRED_FIELD", "Required text field is blank")
        return text

    @field_validator("invoice_date", mode="before")
    @classmethod
    def check_invoice_date(cls, v: Any) -> date:
        return _validate_date_field(v, "invoice_date")

    @field_validator("line_amount", mode="before")
    @classmethod
    def check_line_amount(cls, v: Any) -> Decimal:
        return _validate_positive_currency(v, "line_amount")

    @field_validator("header_total", mode="before")
    @classmethod
    def check_header_total(cls, v: Any) -> Decimal:
        return _validate_positive_currency(v, "header_total")


class LeaseScheduleRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tenant_id: str
    tenant_name: str
    property_id: str
    unit_number: str
    lease_start_date: date
    lease_end_date: date
    monthly_base_rent: Decimal
    escalation_rate: Decimal

    @field_validator("property_id", mode="before")
    @classmethod
    def check_property(cls, v: Any) -> str:
        return _validate_property_id(v)

    @field_validator("tenant_id", "tenant_name", "unit_number", mode="before")
    @classmethod
    def check_required_str(cls, v: Any) -> str:
        text = str(v or "").strip()
        if not text:
            raise PydanticCustomError("MISSING_REQUIRED_FIELD", "Required text field is blank")
        return text

    @field_validator("lease_start_date", mode="before")
    @classmethod
    def check_start_date(cls, v: Any) -> date:
        return _validate_date_field(v, "lease_start_date")

    @field_validator("lease_end_date", mode="before")
    @classmethod
    def check_end_date(cls, v: Any) -> date:
        return _validate_date_field(v, "lease_end_date")

    @field_validator("monthly_base_rent", mode="before")
    @classmethod
    def check_rent(cls, v: Any) -> Decimal:
        return _validate_positive_currency(v, "monthly_base_rent")

    @field_validator("escalation_rate", mode="before")
    @classmethod
    def check_escalation(cls, v: Any) -> Decimal:
        try:
            rate = parse_percentage(v)
        except ValueError as exc:
            raise PydanticCustomError(
                "INVALID_ESCALATION_RATE",
                "escalation_rate could not be parsed: {detail}",
                {"detail": str(exc)},
            ) from exc
        if rate < Decimal("0.0000") or rate > Decimal("1.0000"):
            raise PydanticCustomError(
                "INVALID_ESCALATION_RATE",
                "escalation_rate must be between 0% and 100%, got {rate}",
                {"rate": str(rate)},
            )
        return rate

    @model_validator(mode="after")
    def check_date_order(self) -> LeaseScheduleRecord:
        if self.lease_end_date <= self.lease_start_date:
            raise PydanticCustomError(
                "INVALID_LEASE_DATES",
                "lease_end_date ({end}) must be after lease_start_date ({start})",
                {"start": str(self.lease_start_date), "end": str(self.lease_end_date)},
            )
        return self

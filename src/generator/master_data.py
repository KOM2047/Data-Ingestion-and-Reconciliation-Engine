"""Shared deterministic master data for synthetic real estate financial files."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class PropertyRecord:
    property_id: str
    property_name: str
    property_type: str
    region: str
    total_units: int


@dataclass(frozen=True)
class TenantRecord:
    tenant_id: str
    tenant_name: str
    property_id: str
    unit_number: str
    lease_start_date: date
    lease_end_date: date
    monthly_base_rent: Decimal
    escalation_rate: Decimal


@dataclass(frozen=True)
class VendorRecord:
    vendor_name: str
    default_category: str


PROPERTIES: tuple[PropertyRecord, ...] = (
    PropertyRecord("PROP-101", "Skyline Tower Apartments", "Multifamily", "Northeast", 120),
    PropertyRecord("PROP-102", "Harborview Retail Plaza", "Retail", "Mid-Atlantic", 45),
    PropertyRecord("PROP-103", "Oakridge Logistics Park", "Industrial", "Midwest", 18),
    PropertyRecord("PROP-104", "Sunset Boulevard Lofts", "Multifamily", "West", 85),
    PropertyRecord("PROP-105", "Midtown Commerce Center", "Office", "Southeast", 60),
)

VALID_PROPERTY_IDS: frozenset[str] = frozenset(p.property_id for p in PROPERTIES)

TENANTS: tuple[TenantRecord, ...] = (
    TenantRecord(
        "TEN-1001", "Elena Rostova", "PROP-101", "12A",
        date(2025, 1, 1), date(2026, 12, 31), Decimal("2450.00"), Decimal("0.0300"),
    ),
    TenantRecord(
        "TEN-1002", "Marcus Vance", "PROP-101", "14B",
        date(2025, 3, 1), date(2027, 2, 28), Decimal("2680.00"), Decimal("0.0350"),
    ),
    TenantRecord(
        "TEN-1003", "Priya Nair", "PROP-101", "08C",
        date(2024, 9, 1), date(2026, 8, 31), Decimal("2150.00"), Decimal("0.0250"),
    ),
    TenantRecord(
        "TEN-1004", "Blue Bottle Roasters LLC", "PROP-102", "R-101",
        date(2024, 1, 1), date(2028, 12, 31), Decimal("5400.00"), Decimal("0.0300"),
    ),
    TenantRecord(
        "TEN-1005", "Harbor Dental Group", "PROP-102", "R-104",
        date(2025, 2, 1), date(2030, 1, 31), Decimal("6250.00"), Decimal("0.0275"),
    ),
    TenantRecord(
        "TEN-1006", "Coastal Fitness Studio", "PROP-102", "R-108",
        date(2024, 6, 1), date(2027, 5, 31), Decimal("4800.00"), Decimal("0.0325"),
    ),
    TenantRecord(
        "TEN-1007", "Midwest Cold Chain Inc.", "PROP-103", "BAY-01",
        date(2023, 7, 1), date(2028, 6, 30), Decimal("12500.00"), Decimal("0.0350"),
    ),
    TenantRecord(
        "TEN-1008", "Heartland Freight Partners", "PROP-103", "BAY-04",
        date(2024, 4, 1), date(2029, 3, 31), Decimal("11200.00"), Decimal("0.0300"),
    ),
    TenantRecord(
        "TEN-1009", "Great Lakes Packaging", "PROP-103", "BAY-07",
        date(2025, 1, 1), date(2027, 12, 31), Decimal("9850.00"), Decimal("0.0250"),
    ),
    TenantRecord(
        "TEN-1010", "Daniela Morales", "PROP-104", "302",
        date(2025, 5, 1), date(2026, 4, 30), Decimal("3100.00"), Decimal("0.0400"),
    ),
    TenantRecord(
        "TEN-1011", "Liam O'Connor", "PROP-104", "405",
        date(2025, 1, 15), date(2027, 1, 14), Decimal("2950.00"), Decimal("0.0300"),
    ),
    TenantRecord(
        "TEN-1012", "Sora Takahashi", "PROP-104", "510",
        date(2024, 11, 1), date(2026, 10, 31), Decimal("3350.00"), Decimal("0.0350"),
    ),
    TenantRecord(
        "TEN-1013", "Vanguard Advisory LLP", "PROP-105", "STE-400",
        date(2024, 1, 1), date(2029, 12, 31), Decimal("8900.00"), Decimal("0.0300"),
    ),
    TenantRecord(
        "TEN-1014", "Peachtree FinTech Corp", "PROP-105", "STE-520",
        date(2025, 1, 1), date(2028, 12, 31), Decimal("7650.00"), Decimal("0.0325"),
    ),
    TenantRecord(
        "TEN-1015", "Southern Horizon Legal", "PROP-105", "STE-610",
        date(2023, 10, 1), date(2026, 9, 30), Decimal("8200.00"), Decimal("0.0275"),
    ),
)

VENDORS: tuple[VendorRecord, ...] = (
    VendorRecord("Apex HVAC Services", "Repairs & Maintenance"),
    VendorRecord("Metro Water & Sewer", "Utilities"),
    VendorRecord("GridLine Electric Co.", "Utilities"),
    VendorRecord("Summit Janitorial LLC", "Janitorial"),
    VendorRecord("Shield Property Insurance", "Insurance"),
    VendorRecord("GreenScape Grounds", "Landscaping"),
    VendorRecord("Vanguard Elevator Corp", "Repairs & Maintenance"),
    VendorRecord("Beacon Security Systems", "Security"),
)

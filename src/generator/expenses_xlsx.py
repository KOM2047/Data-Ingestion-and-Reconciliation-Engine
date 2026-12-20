"""Synthetic messy multi-tab Expense & Utility Tracker XLSX generator."""

from __future__ import annotations

import io
import random
import zipfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from src.generator.master_data import PROPERTIES, VENDORS

HEADERS = ["Property ID", "Vendor", "Expense Date", "Category", "Description", "Amount"]
FIXED_TIMESTAMP = datetime(2026, 4, 1, 0, 0, 0)


def _format_date(d: date, rng: random.Random) -> str:
    fmt = rng.choice(["iso", "us_slash", "mon_dash"])
    if fmt == "iso":
        return d.strftime("%Y-%m-%d")
    if fmt == "us_slash":
        return d.strftime("%m/%d/%Y")
    return d.strftime("%d-%b-%Y")


def _format_currency(amount: Decimal, rng: random.Random) -> str:
    return rng.choice([f"${amount:,.2f}", f"{amount:.2f}", f" ${amount:,.2f}"])


def _setup_sheet_banner(ws, title: str, subtitle: str) -> None:
    """Create merged title banners in rows 1-2, blank row 3, and headers on row 4."""
    ws.merge_cells("A1:F1")
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=13)
    ws["A1"].alignment = Alignment(horizontal="center")

    ws.merge_cells("A2:F2")
    ws["A2"] = subtitle
    ws["A2"].font = Font(italic=True, size=10)
    ws["A2"].alignment = Alignment(horizontal="center")

    # Row 3 intentionally left blank
    header_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    for col_idx, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=4, column=col_idx, value=header)
        cell.font = Font(bold=True)
        cell.fill = header_fill


def generate_expenses_xlsx(output_dir: Path, seed: int = 42) -> Path:
    """Generate a deterministic multi-tab messy XLSX expense & utility workbook."""
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "expense_utility_tracker_2026_q1.xlsx"
    rng = random.Random(seed + 100)

    wb = Workbook()
    wb.properties.created = FIXED_TIMESTAMP
    wb.properties.modified = FIXED_TIMESTAMP
    wb.properties.creator = "Reconciliation Engine Generator"

    # -------------------------------------------------------------------------
    # Tab 1: Operating_Expenses
    # -------------------------------------------------------------------------
    ws_ops = wb.active
    ws_ops.title = "Operating_Expenses"
    _setup_sheet_banner(
        ws_ops,
        "Q1 2026 Operating Expenses - Property Management",
        "Exported from Regional Accounting Workbook - Internal Use Only",
    )

    ops_vendors = [v for v in VENDORS if v.default_category != "Utilities"]
    jan_total = Decimal("0.00")
    feb_mar_total = Decimal("0.00")

    # January rows
    for prop in PROPERTIES:
        vendor = rng.choice(ops_vendors)
        amt = Decimal(str(rng.randrange(450, 3200, 25))) + Decimal("0.50")
        jan_total += amt
        ws_ops.append(
            [
                prop.property_id,
                vendor.vendor_name,
                _format_date(date(2026, 1, rng.randint(5, 28)), rng),
                vendor.default_category,
                f"Jan {vendor.default_category} service",
                _format_currency(amt, rng),
            ]
        )

    # Embedded subtotal row (should be quarantined as EMBEDDED_SUBTOTAL)
    ws_ops.append(["SUBTOTAL", "", "", "", "January Operating Subtotal", f"${jan_total:,.2f}"])

    # February & March rows
    for month in (2, 3):
        for prop in PROPERTIES:
            vendor = rng.choice(ops_vendors)
            amt = Decimal(str(rng.randrange(500, 3500, 25))) + Decimal("0.75")
            feb_mar_total += amt
            ws_ops.append(
                [
                    prop.property_id,
                    vendor.vendor_name,
                    _format_date(date(2026, month, rng.randint(4, 26)), rng),
                    vendor.default_category,
                    f"Month {month:02d} {vendor.default_category} service",
                    _format_currency(amt, rng),
                ]
            )

    # Anomalous rows: Unknown property & negative amount
    ws_ops.append(
        [
            "PROP-888",
            "Apex HVAC Services",
            "2026-03-12",
            "Repairs & Maintenance",
            "Mis-coded property chiller repair",
            "$1,120.00",
        ]
    )
    ws_ops.append(
        [
            "PROP-103",
            "GreenScape Grounds",
            "03/18/2026",
            "Landscaping",
            "Unapproved negative adjustment",
            "-$320.00",
        ]
    )

    # Embedded grand total & trailing note rows
    ws_ops.append(
        [
            "TOTAL",
            "",
            "",
            "",
            "Q1 Operating Grand Total",
            f"${(jan_total + feb_mar_total):,.2f}",
        ]
    )
    ws_ops.append(
        [
            "NOTE:",
            "",
            "",
            "",
            "Pending Q1 CFO sign-off; exclude accrual estimates.",
            "",
        ]
    )

    # -------------------------------------------------------------------------
    # Tab 2: Utility_Bills
    # -------------------------------------------------------------------------
    ws_util = wb.create_sheet(title="Utility_Bills")
    _setup_sheet_banner(
        ws_util,
        "Q1 2026 Utility Tracker - Electric & Water",
        "Compiled from Municipal & Grid Billing Portals",
    )

    util_vendors = [v for v in VENDORS if v.default_category == "Utilities"]
    util_subtotal = Decimal("0.00")

    for month in (1, 2, 3):
        for prop in PROPERTIES:
            vendor = util_vendors[(month + int(prop.property_id.split("-")[1])) % len(util_vendors)]
            amt = Decimal(str(rng.randrange(800, 4200, 10))) + Decimal("0.25")
            util_subtotal += amt
            ws_util.append(
                [
                    prop.property_id,
                    vendor.vendor_name,
                    _format_date(date(2026, month, rng.randint(10, 25)), rng),
                    "Utilities",
                    f"Q1 M{month} metered usage - {prop.property_id}",
                    _format_currency(amt, rng),
                ]
            )

    # Embedded subtotal + trailing note on Tab 2
    ws_util.append(
        ["SUBTOTAL", "", "", "", "Q1 Utility Bills Subtotal", f"${util_subtotal:,.2f}"]
    )
    ws_util.append(
        [
            "NOTE:",
            "",
            "",
            "",
            "Water sub-metering rebate pending for PROP-101.",
            "N/A",
        ]
    )

    # Save deterministically by normalizing ZIP entry timestamps inside the .xlsx archive
    raw_buf = io.BytesIO()
    wb.save(raw_buf)
    raw_buf.seek(0)
    fixed_zip_dt = (2026, 4, 1, 0, 0, 0)
    with zipfile.ZipFile(raw_buf, "r") as zin, zipfile.ZipFile(
        output_path, "w", compression=zipfile.ZIP_DEFLATED
    ) as zout:
        for info in sorted(zin.infolist(), key=lambda i: i.filename):
            data = zin.read(info.filename)
            new_info = zipfile.ZipInfo(filename=info.filename, date_time=fixed_zip_dt)
            new_info.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(new_info, data)
    return output_path

"""Synthetic multi-page PDF generators for Vendor Invoices and Lease Schedules."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.generator.master_data import TENANTS


@dataclass(frozen=True)
class InvoiceLineItem:
    category: str
    description: str
    line_amount: Decimal


@dataclass(frozen=True)
class SyntheticInvoice:
    invoice_number: str
    property_id: str
    vendor_name: str
    invoice_date: str
    header_total: Decimal
    line_items: tuple[InvoiceLineItem, ...]


SYNTHETIC_INVOICES: tuple[SyntheticInvoice, ...] = (
    SyntheticInvoice(
        invoice_number="INV-2026-001",
        property_id="PROP-101",
        vendor_name="Apex HVAC Services",
        invoice_date="2026-01-22",
        header_total=Decimal("4250.00"),
        line_items=(
            InvoiceLineItem(
                "Repairs & Maintenance",
                "Rooftop chiller compressor overhaul",
                Decimal("2850.00"),
            ),
            InvoiceLineItem(
                "Repairs & Maintenance",
                "High-efficiency air filter replacement",
                Decimal("650.00"),
            ),
            InvoiceLineItem(
                "Repairs & Maintenance",
                "Diagnostic calibration & labor",
                Decimal("750.00"),
            ),
        ),
    ),
    SyntheticInvoice(
        invoice_number="INV-2026-002",
        property_id="PROP-102",
        vendor_name="Shield Property Insurance",
        invoice_date="2026-02-05",
        header_total=Decimal("6800.00"),
        line_items=(
            InvoiceLineItem("Insurance", "Q1 Commercial Property Liability", Decimal("4600.00")),
            InvoiceLineItem("Insurance", "Flood & Storm Deductible Rider", Decimal("2200.00")),
        ),
    ),
    # Intentional mismatch: line items sum to $3,450.00, header prints $3,600.00 ($150 variance)
    SyntheticInvoice(
        invoice_number="INV-2026-003",
        property_id="PROP-103",
        vendor_name="Vanguard Elevator Corp",
        invoice_date="2026-02-19",
        header_total=Decimal("3600.00"),
        line_items=(
            InvoiceLineItem(
                "Repairs & Maintenance",
                "Freight elevator hydraulic seal kit",
                Decimal("2100.00"),
            ),
            InvoiceLineItem(
                "Repairs & Maintenance",
                "Annual safety load test",
                Decimal("1350.00"),
            ),
        ),
    ),
    SyntheticInvoice(
        invoice_number="INV-2026-004",
        property_id="PROP-105",
        vendor_name="Beacon Security Systems",
        invoice_date="2026-03-14",
        header_total=Decimal("2975.50"),
        line_items=(
            InvoiceLineItem(
                "Security",
                "Lobby access control firmware upgrade",
                Decimal("1425.50"),
            ),
            InvoiceLineItem(
                "Security",
                "Parking deck CCTV camera replacement",
                Decimal("1550.00"),
            ),
        ),
    ),
)


def _table_style() -> TableStyle:
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6FA")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
    )


def generate_vendor_invoices_pdf(output_dir: Path) -> Path:
    """Generate a deterministic 4-page vendor invoices PDF (1 invoice per page)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "vendor_invoices_2026_q1.pdf"

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        invariant=1,
        title="Q1 2026 Vendor Invoices",
        author="Reconciliation Engine Generator",
    )

    story = []
    for idx, inv in enumerate(SYNTHETIC_INVOICES):
        story.append(Paragraph(f"<b>VENDOR INVOICE — {inv.invoice_number}</b>", styles["Title"]))
        story.append(Spacer(1, 0.15 * inch))

        meta_lines = [
            f"Invoice Number: {inv.invoice_number}",
            f"Property ID: {inv.property_id}",
            f"Vendor: {inv.vendor_name}",
            f"Invoice Date: {inv.invoice_date}",
            f"Header Total: ${inv.header_total:,.2f}",
        ]
        for line in meta_lines:
            story.append(Paragraph(line, styles["Normal"]))
        story.append(Spacer(1, 0.2 * inch))

        table_data = [["Category", "Description", "Line Amount"]]
        for item in inv.line_items:
            table_data.append([item.category, item.description, f"${item.line_amount:,.2f}"])

        table = Table(table_data, colWidths=[1.8 * inch, 4.0 * inch, 1.4 * inch])
        table.setStyle(_table_style())
        story.append(table)

        if idx < len(SYNTHETIC_INVOICES) - 1:
            story.append(PageBreak())

    doc.build(story)
    return output_path


def generate_lease_schedules_pdf(output_dir: Path) -> Path:
    """Generate a deterministic 2-page PDF of tenant lease schedules."""
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "lease_schedules_2026.pdf"

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=0.4 * inch,
        rightMargin=0.4 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        invariant=1,
        title="2026 Portfolio Lease Schedules",
        author="Reconciliation Engine Generator",
    )

    headers = [
        "Tenant ID",
        "Tenant Name",
        "Property ID",
        "Unit",
        "Lease Start",
        "Lease End",
        "Monthly Rent",
        "Escalation",
    ]
    all_rows = [
        [
            t.tenant_id,
            t.tenant_name,
            t.property_id,
            t.unit_number,
            t.lease_start_date.strftime("%Y-%m-%d"),
            t.lease_end_date.strftime("%Y-%m-%d"),
            f"${t.monthly_base_rent:,.2f}",
            f"{t.escalation_rate * Decimal('100'):.2f}%",
        ]
        for t in TENANTS
    ]

    # Inject 1 intentional anomalous lease schedule row (invalid date range & unknown property)
    all_rows.append(
        [
            "TEN-9999",
            "Expired Test Lease Corp",
            "PROP-999",
            "X-00",
            "2026-06-01",
            "2025-05-31",
            "$1,500.00",
            "3.00%",
        ]
    )

    page_chunks = [all_rows[:8], all_rows[8:]]
    col_widths = [
        0.78 * inch,
        1.75 * inch,
        0.78 * inch,
        0.65 * inch,
        0.82 * inch,
        0.82 * inch,
        0.92 * inch,
        0.72 * inch,
    ]

    story = []
    for page_idx, chunk in enumerate(page_chunks):
        story.append(
            Paragraph(
                f"<b>PORTFOLIO LEASE SCHEDULE — PAGE {page_idx + 1}</b>",
                styles["Heading2"],
            )
        )
        story.append(Spacer(1, 0.15 * inch))

        table = Table([headers, *chunk], colWidths=col_widths)
        table.setStyle(_table_style())
        story.append(table)

        if page_idx < len(page_chunks) - 1:
            story.append(PageBreak())

    doc.build(story)
    return output_path

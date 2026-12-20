"""Multi-page PDF extractors for vendor invoices and lease schedules using pdfplumber."""

from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

from src.bronze.extractors import ExtractedRow

_META_PATTERNS: dict[str, re.Pattern[str]] = {
    "invoice_number": re.compile(r"Invoice Number:\s*(.+)", re.IGNORECASE),
    "property_id": re.compile(r"Property ID:\s*(.+)", re.IGNORECASE),
    "vendor_name": re.compile(r"Vendor:\s*(.+)", re.IGNORECASE),
    "invoice_date": re.compile(r"Invoice Date:\s*(.+)", re.IGNORECASE),
    "header_total": re.compile(r"Header Total:\s*(.+)", re.IGNORECASE),
}


def _clean_cell(value: str | None) -> str:
    if value is None:
        return ""
    return " ".join(value.split())


def _parse_invoice_metadata(page_text: str) -> dict[str, str]:
    metadata: dict[str, str] = {}
    for key, pattern in _META_PATTERNS.items():
        match = pattern.search(page_text)
        metadata[key] = match.group(1).strip() if match else ""
    return metadata


def extract_invoice_pdf(file_path: Path) -> list[ExtractedRow]:
    """Extract line items from a multi-page vendor invoices PDF with page-level metadata."""
    extracted: list[ExtractedRow] = []
    with pdfplumber.open(file_path) as pdf:
        for page_idx, page in enumerate(pdf.pages, start=1):
            page_text = page.extract_text() or ""
            metadata = _parse_invoice_metadata(page_text)
            tables = page.extract_tables() or []

            line_idx = 0
            for table in tables:
                for row in table:
                    cleaned = [_clean_cell(cell) for cell in row]
                    if len(cleaned) < 3:
                        continue
                    # Skip table header row
                    if cleaned[0].lower() == "category" and cleaned[2].lower() == "line amount":
                        continue
                    if not any(cleaned):
                        continue
                    line_idx += 1
                    payload = {
                        **metadata,
                        "category": cleaned[0],
                        "line_description": cleaned[1],
                        "line_amount": cleaned[2],
                    }
                    extracted.append(
                        ExtractedRow(
                            source_row_number=line_idx,
                            pdf_page_number=page_idx,
                            raw_payload=payload,
                        )
                    )
    return extracted


def extract_lease_schedules_pdf(file_path: Path) -> list[ExtractedRow]:
    """Extract tenant lease schedule rows from a multi-page PDF."""
    extracted: list[ExtractedRow] = []
    with pdfplumber.open(file_path) as pdf:
        for page_idx, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables() or []
            row_idx = 0
            for table in tables:
                for row in table:
                    cleaned = [_clean_cell(cell) for cell in row]
                    if len(cleaned) < 8:
                        continue
                    # Skip table header row
                    if cleaned[0].lower() == "tenant id":
                        continue
                    if not any(cleaned):
                        continue
                    row_idx += 1
                    payload = {
                        "tenant_id": cleaned[0],
                        "tenant_name": cleaned[1],
                        "property_id": cleaned[2],
                        "unit_number": cleaned[3],
                        "lease_start_date": cleaned[4],
                        "lease_end_date": cleaned[5],
                        "monthly_base_rent": cleaned[6],
                        "escalation_rate": cleaned[7],
                    }
                    extracted.append(
                        ExtractedRow(
                            source_row_number=row_idx,
                            pdf_page_number=page_idx,
                            raw_payload=payload,
                        )
                    )
    return extracted

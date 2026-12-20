"""Bronze raw file extractors for CSV, XLSX, and PDF sources."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExtractedRow:
    """Single unmodified raw record extracted from a source file."""

    source_row_number: int
    raw_payload: dict[str, str]
    sheet_name: str | None = None
    pdf_page_number: int | None = None

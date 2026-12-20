"""Multi-tab Excel extractor preserving sheet names, true Excel row numbers, and raw strings."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from src.bronze.extractors import ExtractedRow

HEADER_MAP: dict[str, str] = {
    "property id": "property_id",
    "vendor": "vendor_name",
    "expense date": "expense_date",
    "category": "category",
    "description": "description",
    "amount": "amount",
}
REQUIRED_HEADERS = frozenset(HEADER_MAP.keys())


def _cell_to_raw_str(value: object) -> str:
    if value is None:
        return ""
    return str(value)


def _find_header_row(ws) -> tuple[int, dict[int, str]]:
    """Locate the table header row dynamically (skipping merged title banners)."""
    for row_idx in range(1, ws.max_row + 1):
        values = [ws.cell(row=row_idx, column=c).value for c in range(1, ws.max_column + 1)]
        normalized = {
            c: str(v).strip().lower()
            for c, v in enumerate(values, start=1)
            if v is not None and str(v).strip()
        }
        if REQUIRED_HEADERS.issubset(set(normalized.values())):
            col_map = {
                col_idx: HEADER_MAP[label]
                for col_idx, label in normalized.items()
                if label in HEADER_MAP
            }
            return row_idx, col_map
    raise ValueError(f"Could not locate expected expense headers in sheet '{ws.title}'")


def extract_expenses_xlsx(file_path: Path) -> list[ExtractedRow]:
    """Extract all non-empty rows after the detected header row across every worksheet."""
    wb = load_workbook(filename=file_path, data_only=True, read_only=False)
    extracted: list[ExtractedRow] = []
    try:
        for ws in wb.worksheets:
            header_row_idx, col_map = _find_header_row(ws)
            for row_idx in range(header_row_idx + 1, ws.max_row + 1):
                payload = {
                    field_name: _cell_to_raw_str(ws.cell(row=row_idx, column=col_idx).value)
                    for col_idx, field_name in col_map.items()
                }
                if not any(v.strip() for v in payload.values()):
                    continue
                extracted.append(
                    ExtractedRow(
                        source_row_number=row_idx,
                        sheet_name=ws.title,
                        raw_payload=payload,
                    )
                )
    finally:
        wb.close()
    return extracted

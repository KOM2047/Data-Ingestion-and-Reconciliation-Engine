"""Raw CSV extractor preserving exact string values and physical line numbers."""

from __future__ import annotations

import csv
from pathlib import Path

from src.bronze.extractors import ExtractedRow


def extract_rent_roll_csv(file_path: Path) -> list[ExtractedRow]:
    """Extract all data rows from a PMS rent roll CSV without mutating raw strings."""
    rows: list[ExtractedRow] = []
    with file_path.open("r", newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        for row_number, raw_row in enumerate(reader, start=2):
            # Skip completely blank trailing lines
            if not any((val or "").strip() for val in raw_row.values()):
                continue
            payload = {
                str(key).strip(): ("" if val is None else str(val))
                for key, val in raw_row.items()
                if key is not None
            }
            rows.append(ExtractedRow(source_row_number=row_number, raw_payload=payload))
    return rows

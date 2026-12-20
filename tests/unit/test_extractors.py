"""Unit tests for Bronze CSV, XLSX, and PDF extractors and SHA-256 hashing."""

from __future__ import annotations

from pathlib import Path

from src.bronze.extractors.csv_extractor import extract_rent_roll_csv
from src.bronze.extractors.pdf_extractor import extract_invoice_pdf, extract_lease_schedules_pdf
from src.bronze.extractors.xlsx_extractor import extract_expenses_xlsx
from src.bronze.manifest import compute_file_hash
from src.generator import generate_all_files


def test_csv_extractor_preserves_raw_strings_and_row_numbers(tmp_path: Path) -> None:
    files = generate_all_files(tmp_path, seed=42)
    rows = extract_rent_roll_csv(files["rent_roll"])

    # 45 base rent + 15 ancillary + 7 injected anomalies = 67 rows
    assert len(rows) == 67
    assert rows[0].source_row_number == 2
    assert rows[-1].source_row_number == 68
    # Verify raw strings (e.g. negative/parentheses amounts) are preserved unmodified
    raw_amounts = {r.raw_payload["amount"] for r in rows}
    assert "-$450.00" in raw_amounts
    assert "($200.00)" in raw_amounts


def test_xlsx_extractor_detects_row4_headers_and_preserves_sheets(tmp_path: Path) -> None:
    files = generate_all_files(tmp_path, seed=42)
    rows = extract_expenses_xlsx(files["expenses"])

    sheets = {r.sheet_name for r in rows}
    assert sheets == {"Operating_Expenses", "Utility_Bills"}

    ops_rows = [r for r in rows if r.sheet_name == "Operating_Expenses"]
    util_rows = [r for r in rows if r.sheet_name == "Utility_Bills"]

    # Headers are on Row 4, so first data row on each tab must be Excel Row 5
    assert ops_rows[0].source_row_number == 5
    assert util_rows[0].source_row_number == 5

    # Subtotals and trailing notes are preserved in Bronze for Silver quarantine routing
    ops_prop_ids = [r.raw_payload["property_id"] for r in ops_rows]
    assert "SUBTOTAL" in ops_prop_ids
    assert "TOTAL" in ops_prop_ids
    assert "NOTE:" in ops_prop_ids


def test_pdf_invoice_extractor_captures_pages_and_header_totals(tmp_path: Path) -> None:
    files = generate_all_files(tmp_path, seed=42)
    rows = extract_invoice_pdf(files["invoices"])

    # 4 invoices: 3 + 2 + 2 + 2 = 9 line items across 4 pages
    assert len(rows) == 9
    assert {r.pdf_page_number for r in rows} == {1, 2, 3, 4}

    page3_rows = [r for r in rows if r.pdf_page_number == 3]
    assert len(page3_rows) == 2
    assert page3_rows[0].raw_payload["invoice_number"] == "INV-2026-003"
    assert page3_rows[0].raw_payload["header_total"] == "$3,600.00"
    assert page3_rows[0].source_row_number == 1
    assert page3_rows[1].source_row_number == 2


def test_pdf_lease_schedule_extractor_captures_all_tenants(tmp_path: Path) -> None:
    files = generate_all_files(tmp_path, seed=42)
    rows = extract_lease_schedules_pdf(files["lease_schedules"])

    # 15 valid tenants + 1 injected invalid test lease = 16 rows across 2 pages
    assert len(rows) == 16
    assert {r.pdf_page_number for r in rows} == {1, 2}
    tenant_ids = {r.raw_payload["tenant_id"] for r in rows}
    assert "TEN-1001" in tenant_ids
    assert "TEN-9999" in tenant_ids


def test_compute_file_hash_is_deterministic(tmp_path: Path) -> None:
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"
    files_a = generate_all_files(dir_a, seed=42)
    files_b = generate_all_files(dir_b, seed=42)

    for key in files_a:
        hash_a = compute_file_hash(files_a[key])
        hash_b = compute_file_hash(files_b[key])
        assert len(hash_a) == 64
        assert hash_a == hash_b

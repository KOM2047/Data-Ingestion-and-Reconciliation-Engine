"""End-to-end integration tests: full Medallion run, idempotency, reload, tampering, and trace."""

from __future__ import annotations

import subprocess
from decimal import Decimal

from src.bronze import ingest_all_bronze
from src.config import get_settings
from src.db import get_connection, transaction
from src.generator import generate_all_files
from src.silver import process_all_silver


def _run_dbt(*args: str) -> subprocess.CompletedProcess[str]:
    settings = get_settings()
    cmd = [
        "dbt",
        *args,
        "--project-dir",
        str(settings.dbt_project_dir),
        "--profiles-dir",
        str(settings.dbt_project_dir),
    ]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def test_e2e_full_pipeline_and_zero_variance() -> None:
    settings = get_settings()
    generate_all_files(output_dir=settings.data_raw_dir, seed=settings.generator_seed)

    bronze_results = ingest_all_bronze(
        data_raw_dir=settings.data_raw_dir,
        force_reload=True,
        settings=settings,
    )
    assert len(bronze_results) == 4
    assert sum(r.rows_extracted for r in bronze_results) == 129

    silver_metrics = process_all_silver(settings=settings)
    assert sum(m.rows_scanned for m in silver_metrics) == 129
    assert sum(m.rows_staged for m in silver_metrics) == 112
    assert sum(m.rows_quarantined for m in silver_metrics) == 17

    dbt_res = _run_dbt("build")
    assert dbt_res.returncode == 0, f"dbt build failed:\n{dbt_res.stdout}\n{dbt_res.stderr}"

    with get_connection(settings) as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM gold.mart_reconciliation_audit ORDER BY source_type;")
        audit_rows = cur.fetchall()

    assert len(audit_rows) == 4
    for row in audit_rows:
        assert row["reconciliation_status"] == "BALANCED"
        assert row["row_count_variance"] == 0
        assert row["amount_variance"] == Decimal("0.00")


def test_idempotency_second_run_skips_all_files() -> None:
    settings = get_settings()

    bronze_results = ingest_all_bronze(
        data_raw_dir=settings.data_raw_dir,
        force_reload=False,
        settings=settings,
    )
    assert len(bronze_results) == 4
    assert all(r.action == "SKIPPED" for r in bronze_results)
    assert sum(r.rows_extracted for r in bronze_results) == 0

    silver_metrics = process_all_silver(settings=settings)
    assert sum(m.rows_scanned for m in silver_metrics) == 0
    assert sum(m.rows_staged for m in silver_metrics) == 0
    assert sum(m.rows_quarantined for m in silver_metrics) == 0


def test_force_reload_rebuilds_cleanly_without_duplicates() -> None:
    settings = get_settings()

    bronze_results = ingest_all_bronze(
        data_raw_dir=settings.data_raw_dir,
        force_reload=True,
        settings=settings,
    )
    assert all(r.action == "RELOADED" for r in bronze_results)
    assert sum(r.rows_extracted for r in bronze_results) == 129

    silver_metrics = process_all_silver(settings=settings)
    assert sum(m.rows_staged for m in silver_metrics) == 112
    assert sum(m.rows_quarantined for m in silver_metrics) == 17

    dbt_res = _run_dbt("build")
    assert dbt_res.returncode == 0, f"dbt build failed:\n{dbt_res.stdout}\n{dbt_res.stderr}"


def test_tampering_caught_by_dbt_reconciliation_test() -> None:
    """Drop 1 Silver row and prove assert_zero_reconciliation_variance catches exact variance."""
    settings = get_settings()

    try:
        with transaction(settings) as conn, conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM silver.stg_rent_roll
                WHERE lineage_id = (
                    SELECT lineage_id FROM silver.stg_rent_roll ORDER BY lineage_id LIMIT 1
                )
                RETURNING amount;
                """
            )
            deleted = cur.fetchone()
            assert deleted is not None
            dropped_amount: Decimal = deleted["amount"]

        run_res = _run_dbt(
            "run", "--select", "fact_financial_transactions", "mart_reconciliation_audit"
        )
        assert run_res.returncode == 0, run_res.stdout

        test_res = _run_dbt("test", "--select", "assert_zero_reconciliation_variance")
        assert test_res.returncode != 0, "Expected reconciliation test to FAIL after tampering!"

        with get_connection(settings) as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT row_count_variance, amount_variance, reconciliation_status
                FROM gold.mart_reconciliation_audit
                WHERE source_type = 'rent_roll';
                """
            )
            audit = cur.fetchone()
            assert audit is not None
            assert audit["row_count_variance"] == 1
            assert audit["amount_variance"] == dropped_amount
            assert audit["reconciliation_status"] == "VARIANCE_DETECTED"
    finally:
        # Restore balanced state so subsequent checks see a clean warehouse
        ingest_all_bronze(
            data_raw_dir=settings.data_raw_dir,
            force_reload=True,
            settings=settings,
        )
        process_all_silver(settings=settings)
        restore_res = _run_dbt("build")
        assert restore_res.returncode == 0, restore_res.stdout


def test_gold_to_bronze_lineage_audit_trace() -> None:
    """Verify any Gold fact transaction traces back to exact Excel row or PDF page."""
    settings = get_settings()

    with get_connection(settings) as conn, conn.cursor() as cur:
        # Trace an Excel expense transaction back to sheet_name & row number
        cur.execute(
            """
            SELECT
                f.transaction_id,
                f.amount,
                e.source_file_name,
                e.sheet_name,
                e.source_row_number,
                m.file_hash
            FROM gold.fact_financial_transactions f
            INNER JOIN bronze.raw_expenses e ON e.lineage_id = f.lineage_id
            INNER JOIN bronze.ingestion_manifest m ON m.file_hash = e.file_hash
            WHERE f.source_system = 'expense_tracker_xlsx'
            LIMIT 1;
            """
        )
        excel_trace = cur.fetchone()
        assert excel_trace is not None
        assert excel_trace["source_file_name"] == "expense_utility_tracker_2026_q1.xlsx"
        assert excel_trace["sheet_name"] in ("Operating_Expenses", "Utility_Bills")
        assert excel_trace["source_row_number"] >= 5
        assert len(excel_trace["file_hash"]) == 64

        # Trace a PDF vendor invoice transaction back to pdf_page_number & line index
        cur.execute(
            """
            SELECT
                f.transaction_id,
                f.amount,
                i.source_file_name,
                i.pdf_page_number,
                i.source_row_number,
                i.raw_payload ->> 'invoice_number' AS invoice_number
            FROM gold.fact_financial_transactions f
            INNER JOIN bronze.raw_invoices i ON i.lineage_id = f.lineage_id
            WHERE f.source_system = 'vendor_invoices_pdf'
            LIMIT 1;
            """
        )
        pdf_trace = cur.fetchone()
        assert pdf_trace is not None
        assert pdf_trace["source_file_name"] == "vendor_invoices_2026_q1.pdf"
        assert pdf_trace["pdf_page_number"] in (1, 2, 4)  # Page 3 (INV-2026-003) is quarantined
        assert pdf_trace["source_row_number"] >= 1
        assert pdf_trace["invoice_number"] != "INV-2026-003"

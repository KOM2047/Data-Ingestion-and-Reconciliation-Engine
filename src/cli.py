"""Unified CLI entrypoint for the Real Estate Reconciliation Engine."""

from __future__ import annotations

import argparse
import subprocess
import sys

from src.bronze import ingest_all_bronze
from src.config import Settings, get_settings
from src.db import check_database_health, close_pool, get_connection
from src.generator import generate_all_files
from src.logging_config import configure_logging, get_logger
from src.silver import process_all_silver


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pipeline",
        description="Auditable Real Estate Data Ingestion & Reconciliation Engine",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser(
        "healthcheck", help="Verify PostgreSQL connectivity and Medallion schemas"
    )
    subparsers.add_parser("generate", help="Generate synthetic messy CSV, XLSX, and PDF files")

    ingest_parser = subparsers.add_parser("ingest", help="Run Bronze ingestion & Silver validation")
    ingest_parser.add_argument(
        "--force-reload",
        action="store_true",
        help="Transactionally clear and re-ingest already-processed file hashes",
    )

    subparsers.add_parser("transform", help="Run dbt Core Gold models and reconciliation tests")

    run_all_parser = subparsers.add_parser(
        "run-all", help="Generate -> Ingest -> Transform -> Audit Report"
    )
    run_all_parser.add_argument(
        "--force-reload",
        action="store_true",
        help="Transactionally reload already-processed files during ingestion",
    )

    subparsers.add_parser("audit-report", help="Print the Gold reconciliation audit table")

    test_parser = subparsers.add_parser("test", help="Run pytest unit and integration test suites")
    test_parser.add_argument("pytest_args", nargs=argparse.REMAINDER)

    return parser


def _run_generate(settings: Settings, log) -> int:
    generated = generate_all_files(
        output_dir=settings.data_raw_dir,
        seed=settings.generator_seed,
    )
    log.info(
        "synthetic_data_generated",
        output_dir=str(settings.data_raw_dir),
        seed=settings.generator_seed,
        files={k: str(v) for k, v in generated.items()},
    )
    return 0


def _run_ingest(settings: Settings, log, *, force_reload: bool) -> int:
    bronze_results = ingest_all_bronze(
        data_raw_dir=settings.data_raw_dir,
        force_reload=force_reload,
        settings=settings,
    )
    ingested_count = sum(1 for r in bronze_results if r.action in ("INGESTED", "RELOADED"))
    log.info(
        "bronze_ingestion_summary",
        force_reload=force_reload,
        files_total=len(bronze_results),
        files_ingested=ingested_count,
        files_skipped=sum(1 for r in bronze_results if r.action == "SKIPPED"),
        total_rows_extracted=sum(r.rows_extracted for r in bronze_results),
    )

    silver_metrics = process_all_silver(settings=settings)
    log.info(
        "silver_processing_summary",
        rows_scanned=sum(m.rows_scanned for m in silver_metrics),
        rows_staged=sum(m.rows_staged for m in silver_metrics),
        rows_quarantined=sum(m.rows_quarantined for m in silver_metrics),
    )
    return 0


def _run_transform(settings: Settings, log) -> int:
    cmd = [
        "dbt",
        "build",
        "--project-dir",
        str(settings.dbt_project_dir),
        "--profiles-dir",
        str(settings.dbt_project_dir),
    ]
    log.info("running_dbt_build", command=cmd)
    rc = subprocess.call(cmd)
    log.info("dbt_build_finished", return_code=rc)
    return rc


def _run_audit_report(settings: Settings, log) -> int:
    with get_connection(settings) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    source_file_name,
                    source_type,
                    bronze_row_count,
                    silver_quarantined_row_count,
                    gold_row_count,
                    row_count_variance,
                    bronze_raw_total,
                    silver_quarantined_total,
                    gold_total,
                    amount_variance,
                    reconciliation_status
                FROM gold.mart_reconciliation_audit
                ORDER BY source_type, source_file_name;
                """
            )
            rows = cur.fetchall()

    if not rows:
        log.warning("audit_report_empty")
        return 1

    headers = [
        "Source File",
        "Type",
        "Bronze",
        "Quar",
        "Gold",
        "RowVar",
        "Bronze Total",
        "Quar Total",
        "Gold Total",
        "AmtVar",
        "Status",
    ]
    table_rows = [
        [
            r["source_file_name"],
            r["source_type"],
            str(r["bronze_row_count"]),
            str(r["silver_quarantined_row_count"]),
            str(r["gold_row_count"]),
            str(r["row_count_variance"]),
            f"${r['bronze_raw_total']:,.2f}",
            f"${r['silver_quarantined_total']:,.2f}",
            f"${r['gold_total']:,.2f}",
            f"${r['amount_variance']:,.2f}",
            r["reconciliation_status"],
        ]
        for r in rows
    ]

    widths = [
        max(len(headers[i]), *(len(row[i]) for row in table_rows)) for i in range(len(headers))
    ]
    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    header_line = "| " + " | ".join(headers[i].ljust(widths[i]) for i in range(len(headers))) + " |"

    print("\n=== GOLD RECONCILIATION AUDIT REPORT ===")
    print(sep)
    print(header_line)
    print(sep)
    for row in table_rows:
        line = "| " + " | ".join(row[i].ljust(widths[i]) for i in range(len(row))) + " |"
        print(line)
    print(sep)

    all_balanced = all(r["reconciliation_status"] == "BALANCED" for r in rows)
    log.info(
        "audit_report_complete",
        files_audited=len(rows),
        all_balanced=all_balanced,
    )
    return 0 if all_balanced else 1


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    configure_logging(settings)
    log = get_logger("pipeline.cli")

    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "healthcheck":
            status = check_database_health(settings)
            log.info("database_healthcheck", **status)
            return 0 if status["healthy"] else 1

        if args.command == "generate":
            return _run_generate(settings, log)

        if args.command == "ingest":
            return _run_ingest(settings, log, force_reload=args.force_reload)

        if args.command == "transform":
            return _run_transform(settings, log)

        if args.command == "audit-report":
            return _run_audit_report(settings, log)

        if args.command == "run-all":
            _run_generate(settings, log)
            _run_ingest(settings, log, force_reload=args.force_reload)
            rc = _run_transform(settings, log)
            if rc != 0:
                return rc
            return _run_audit_report(settings, log)

        if args.command == "test":
            cmd = ["pytest", *args.pytest_args]
            log.info("running_pytest", command=cmd)
            return subprocess.call(cmd)

        log.warning("unknown_command", command=args.command)
        return 1
    finally:
        close_pool()


if __name__ == "__main__":
    sys.exit(main())

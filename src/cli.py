"""Unified CLI entrypoint for the Real Estate Reconciliation Engine."""

from __future__ import annotations

import argparse
import subprocess
import sys

from src.bronze import ingest_all_bronze
from src.config import get_settings
from src.db import check_database_health, close_pool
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
    subparsers.add_parser("run-all", help="Generate -> Ingest -> Transform -> Audit Report")
    subparsers.add_parser("audit-report", help="Print the Gold reconciliation audit table")

    test_parser = subparsers.add_parser("test", help="Run pytest unit and integration test suites")
    test_parser.add_argument("pytest_args", nargs=argparse.REMAINDER)

    return parser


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

        if args.command == "ingest":
            bronze_results = ingest_all_bronze(
                data_raw_dir=settings.data_raw_dir,
                force_reload=args.force_reload,
                settings=settings,
            )
            ingested_count = sum(
                1 for r in bronze_results if r.action in ("INGESTED", "RELOADED")
            )
            log.info(
                "bronze_ingestion_summary",
                force_reload=args.force_reload,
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

        if args.command == "transform":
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

        if args.command == "test":
            cmd = ["pytest", *args.pytest_args]
            log.info("running_pytest", command=cmd)
            return subprocess.call(cmd)

        log.warning("command_not_implemented_yet", command=args.command)
        return 1
    finally:
        close_pool()


if __name__ == "__main__":
    sys.exit(main())

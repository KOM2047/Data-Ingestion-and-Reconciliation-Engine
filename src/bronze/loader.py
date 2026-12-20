"""Transactional immutable Bronze JSONB loader with SHA-256 idempotency."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from psycopg.types.json import Jsonb

from src.bronze.extractors import ExtractedRow
from src.bronze.extractors.csv_extractor import extract_rent_roll_csv
from src.bronze.extractors.pdf_extractor import extract_invoice_pdf, extract_lease_schedules_pdf
from src.bronze.extractors.xlsx_extractor import extract_expenses_xlsx
from src.bronze.manifest import (
    compute_file_hash,
    get_manifest_entry,
    mark_manifest_completed,
    purge_file_hash,
    register_manifest_start,
)
from src.config import Settings, get_settings
from src.db import transaction
from src.logging_config import get_logger

log = get_logger("pipeline.bronze")


@dataclass(frozen=True)
class FileIngestionResult:
    source_file_name: str
    file_hash: str
    source_type: str
    action: str  # "INGESTED" | "RELOADED" | "SKIPPED"
    rows_extracted: int


def classify_source_file(file_path: Path) -> str | None:
    """Map a raw file path to its Bronze source_type."""
    name = file_path.name.lower()
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        return "rent_roll"
    if suffix == ".xlsx":
        return "expenses"
    if suffix == ".pdf":
        if "lease" in name:
            return "lease_schedules"
        return "invoices"
    return None


def _extract_rows(file_path: Path, source_type: str) -> list[ExtractedRow]:
    if source_type == "rent_roll":
        return extract_rent_roll_csv(file_path)
    if source_type == "expenses":
        return extract_expenses_xlsx(file_path)
    if source_type == "invoices":
        return extract_invoice_pdf(file_path)
    if source_type == "lease_schedules":
        return extract_lease_schedules_pdf(file_path)
    raise ValueError(f"Unsupported source_type: {source_type}")


def _insert_bronze_rows(
    conn,
    *,
    source_type: str,
    file_hash: str,
    source_file_name: str,
    rows: list[ExtractedRow],
) -> None:
    with conn.cursor() as cur:
        if source_type == "rent_roll":
            cur.executemany(
                """
                INSERT INTO bronze.raw_rent_roll (
                    lineage_id, file_hash, source_file_name, source_row_number, raw_payload
                )
                VALUES (%s, %s, %s, %s, %s);
                """,
                [
                    (
                        uuid.uuid4(),
                        file_hash,
                        source_file_name,
                        r.source_row_number,
                        Jsonb(r.raw_payload),
                    )
                    for r in rows
                ],
            )
        elif source_type == "expenses":
            cur.executemany(
                """
                INSERT INTO bronze.raw_expenses (
                    lineage_id, file_hash, source_file_name, sheet_name,
                    source_row_number, raw_payload
                )
                VALUES (%s, %s, %s, %s, %s, %s);
                """,
                [
                    (
                        uuid.uuid4(),
                        file_hash,
                        source_file_name,
                        r.sheet_name or "",
                        r.source_row_number,
                        Jsonb(r.raw_payload),
                    )
                    for r in rows
                ],
            )
        elif source_type == "invoices":
            cur.executemany(
                """
                INSERT INTO bronze.raw_invoices (
                    lineage_id, file_hash, source_file_name, pdf_page_number,
                    source_row_number, raw_payload
                )
                VALUES (%s, %s, %s, %s, %s, %s);
                """,
                [
                    (
                        uuid.uuid4(),
                        file_hash,
                        source_file_name,
                        r.pdf_page_number or 0,
                        r.source_row_number,
                        Jsonb(r.raw_payload),
                    )
                    for r in rows
                ],
            )
        elif source_type == "lease_schedules":
            cur.executemany(
                """
                INSERT INTO bronze.raw_lease_schedules (
                    lineage_id, file_hash, source_file_name, pdf_page_number,
                    source_row_number, raw_payload
                )
                VALUES (%s, %s, %s, %s, %s, %s);
                """,
                [
                    (
                        uuid.uuid4(),
                        file_hash,
                        source_file_name,
                        r.pdf_page_number or 0,
                        r.source_row_number,
                        Jsonb(r.raw_payload),
                    )
                    for r in rows
                ],
            )
        else:
            raise ValueError(f"Unsupported source_type: {source_type}")


def ingest_file_to_bronze(
    file_path: Path,
    *,
    force_reload: bool = False,
    settings: Settings | None = None,
) -> FileIngestionResult:
    """Idempotently ingest a single raw file into Bronze within one transaction."""
    source_type = classify_source_file(file_path)
    if source_type is None:
        raise ValueError(f"Unrecognized file type for Bronze ingestion: {file_path.name}")

    file_hash = compute_file_hash(file_path)
    file_size = file_path.stat().st_size

    with transaction(settings) as conn:
        existing = get_manifest_entry(conn, file_hash)
        if existing and existing["status"] == "COMPLETED" and not force_reload:
            log.info(
                "bronze_file_skipped",
                source_file_name=file_path.name,
                source_type=source_type,
                file_hash=file_hash[:12],
                reason="already_ingested",
            )
            return FileIngestionResult(
                source_file_name=file_path.name,
                file_hash=file_hash,
                source_type=source_type,
                action="SKIPPED",
                rows_extracted=0,
            )

        action = "INGESTED"
        if existing is not None:
            purge_file_hash(conn, file_hash)
            action = "RELOADED"

        rows = _extract_rows(file_path, source_type)

        register_manifest_start(
            conn,
            file_hash=file_hash,
            source_file_name=file_path.name,
            source_type=source_type,
            file_size_bytes=file_size,
        )
        _insert_bronze_rows(
            conn,
            source_type=source_type,
            file_hash=file_hash,
            source_file_name=file_path.name,
            rows=rows,
        )
        mark_manifest_completed(conn, file_hash=file_hash, rows_extracted=len(rows))

    log.info(
        "bronze_file_loaded",
        source_file_name=file_path.name,
        source_type=source_type,
        file_hash=file_hash[:12],
        action=action,
        rows_extracted=len(rows),
    )
    return FileIngestionResult(
        source_file_name=file_path.name,
        file_hash=file_hash,
        source_type=source_type,
        action=action,
        rows_extracted=len(rows),
    )


def ingest_all_bronze(
    data_raw_dir: Path | None = None,
    *,
    force_reload: bool = False,
    settings: Settings | None = None,
) -> list[FileIngestionResult]:
    """Discover and ingest all supported raw files from data_raw_dir into Bronze."""
    cfg = settings or get_settings()
    raw_dir = data_raw_dir or cfg.data_raw_dir

    candidates = sorted(
        p for p in raw_dir.iterdir() if p.is_file() and classify_source_file(p) is not None
    )
    results: list[FileIngestionResult] = []
    for file_path in candidates:
        results.append(
            ingest_file_to_bronze(file_path, force_reload=force_reload, settings=cfg)
        )
    return results

"""SHA-256 file manifest tracking, idempotency checks, and --force-reload cleanup."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import psycopg

# Reverse dependency order for transactional --force-reload cleanup
PURGE_TABLES_ORDER: tuple[str, ...] = (
    "silver.stg_rent_roll",
    "silver.stg_expenses",
    "silver.stg_invoices",
    "silver.stg_lease_schedules",
    "silver.quarantine_records",
    "bronze.raw_rent_roll",
    "bronze.raw_expenses",
    "bronze.raw_invoices",
    "bronze.raw_lease_schedules",
    "bronze.ingestion_manifest",
)


def compute_file_hash(file_path: Path, chunk_size: int = 65536) -> str:
    """Compute the hex SHA-256 digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def get_manifest_entry(conn: psycopg.Connection[Any], file_hash: str) -> dict[str, Any] | None:
    """Fetch an existing manifest row by SHA-256 file_hash, if present."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT file_hash, source_file_name, source_type, file_size_bytes,
                   status, rows_extracted, ingested_at
            FROM bronze.ingestion_manifest
            WHERE file_hash = %s;
            """,
            (file_hash,),
        )
        return cur.fetchone()


def purge_file_hash(conn: psycopg.Connection[Any], file_hash: str) -> None:
    """Delete all Silver & Bronze rows for a file_hash in reverse FK order."""
    with conn.cursor() as cur:
        for table in PURGE_TABLES_ORDER:
            cur.execute(f"DELETE FROM {table} WHERE file_hash = %s;", (file_hash,))


def register_manifest_start(
    conn: psycopg.Connection[Any],
    *,
    file_hash: str,
    source_file_name: str,
    source_type: str,
    file_size_bytes: int,
) -> None:
    """Insert a new PROCESSING manifest record."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO bronze.ingestion_manifest (
                file_hash, source_file_name, source_type, file_size_bytes, status, rows_extracted
            )
            VALUES (%s, %s, %s, %s, 'PROCESSING', 0);
            """,
            (file_hash, source_file_name, source_type, file_size_bytes),
        )


def mark_manifest_completed(
    conn: psycopg.Connection[Any],
    *,
    file_hash: str,
    rows_extracted: int,
) -> None:
    """Mark a manifest entry as COMPLETED with final row count."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE bronze.ingestion_manifest
            SET status = 'COMPLETED', rows_extracted = %s, ingested_at = NOW()
            WHERE file_hash = %s;
            """,
            (rows_extracted, file_hash),
        )


def mark_manifest_failed(conn: psycopg.Connection[Any], *, file_hash: str) -> None:
    """Mark a manifest entry as FAILED."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE bronze.ingestion_manifest
            SET status = 'FAILED', ingested_at = NOW()
            WHERE file_hash = %s;
            """,
            (file_hash,),
        )

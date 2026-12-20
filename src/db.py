"""PostgreSQL connection pool and transactional helpers using psycopg3."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from src.config import Settings, get_settings

EXPECTED_SCHEMAS = ("bronze", "silver", "gold")
EXPECTED_TABLES = {
    "bronze": (
        "ingestion_manifest",
        "raw_rent_roll",
        "raw_expenses",
        "raw_invoices",
        "raw_lease_schedules",
    ),
    "silver": (
        "stg_rent_roll",
        "stg_expenses",
        "stg_invoices",
        "stg_lease_schedules",
        "quarantine_records",
    ),
}

_pool: ConnectionPool | None = None


def get_pool(settings: Settings | None = None) -> ConnectionPool:
    """Return a lazily initialized singleton psycopg3 connection pool."""
    global _pool
    if _pool is None:
        cfg = settings or get_settings()
        _pool = ConnectionPool(
            conninfo=cfg.dsn,
            min_size=1,
            max_size=10,
            open=True,
            kwargs={"row_factory": dict_row},
        )
    return _pool


def close_pool() -> None:
    """Close the global connection pool if open."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def get_connection(settings: Settings | None = None) -> Iterator[psycopg.Connection[Any]]:
    """Borrow a connection from the pool."""
    pool = get_pool(settings)
    with pool.connection() as conn:
        yield conn


@contextmanager
def transaction(settings: Settings | None = None) -> Iterator[psycopg.Connection[Any]]:
    """Execute a block inside an explicit database transaction (commit or rollback)."""
    with get_connection(settings) as conn:
        with conn.transaction():
            yield conn


def check_database_health(settings: Settings | None = None) -> dict[str, Any]:
    """Verify PostgreSQL connectivity and confirm Medallion schemas/tables exist."""
    with get_connection(settings) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database() AS db, version() AS version;")
            db_info = cur.fetchone()

            cur.execute(
                """
                SELECT schema_name
                FROM information_schema.schemata
                WHERE schema_name = ANY(%s)
                ORDER BY schema_name;
                """,
                (list(EXPECTED_SCHEMAS),),
            )
            schemas = [row["schema_name"] for row in cur.fetchall()]

            cur.execute(
                """
                SELECT table_schema, table_name
                FROM information_schema.tables
                WHERE table_schema = ANY(%s)
                  AND table_type = 'BASE TABLE'
                ORDER BY table_schema, table_name;
                """,
                (list(EXPECTED_TABLES.keys()),),
            )
            found_tables: dict[str, list[str]] = {"bronze": [], "silver": []}
            for row in cur.fetchall():
                found_tables[row["table_schema"]].append(row["table_name"])

    missing_schemas = sorted(set(EXPECTED_SCHEMAS) - set(schemas))
    missing_tables = [
        f"{schema}.{table}"
        for schema, tables in EXPECTED_TABLES.items()
        for table in tables
        if table not in found_tables.get(schema, [])
    ]

    return {
        "healthy": not missing_schemas and not missing_tables,
        "database": db_info["db"] if db_info else None,
        "schemas": schemas,
        "tables": found_tables,
        "missing_schemas": missing_schemas,
        "missing_tables": missing_tables,
    }

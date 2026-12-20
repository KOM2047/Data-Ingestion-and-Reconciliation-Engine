"""Idempotent Bronze -> Silver validator and quarantine router."""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from psycopg.types.json import Jsonb
from pydantic import ValidationError

from src.config import Settings, get_settings
from src.db import transaction
from src.logging_config import get_logger
from src.silver.parsers import parse_currency_safe
from src.silver.schemas import (
    ExpenseRecord,
    InvoiceLineRecord,
    LeaseScheduleRecord,
    RentRollRecord,
    classify_expense_non_data_row,
    extract_error_code_and_message,
)

log = get_logger("pipeline.silver")


@dataclass(frozen=True)
class SilverSourceMetrics:
    source_table: str
    rows_scanned: int
    rows_staged: int
    rows_quarantined: int
    staged_amount: Decimal
    quarantined_amount: Decimal
    error_breakdown: dict[str, int]


def _insert_quarantine_rows(conn, rows: list[tuple[Any, ...]]) -> None:
    if not rows:
        return
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO silver.quarantine_records (
                quarantine_id, lineage_id, file_hash, source_table,
                raw_payload, parsed_amount, error_code, error_message
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s);
            """,
            rows,
        )


def _fetch_unprocessed(conn, bronze_table: str, silver_table: str) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT b.lineage_id, b.file_hash, b.source_row_number, b.raw_payload
            FROM bronze.{bronze_table} b
            LEFT JOIN silver.{silver_table} s ON s.lineage_id = b.lineage_id
            LEFT JOIN silver.quarantine_records q ON q.lineage_id = b.lineage_id
            WHERE s.lineage_id IS NULL
              AND q.lineage_id IS NULL
            ORDER BY b.file_hash, b.source_row_number, b.lineage_id;
            """
        )
        return list(cur.fetchall())


def process_rent_roll(settings: Settings | None = None) -> SilverSourceMetrics:
    """Validate Bronze rent roll rows into silver.stg_rent_roll or quarantine."""
    staged_rows: list[tuple[Any, ...]] = []
    quarantine_rows: list[tuple[Any, ...]] = []
    error_counts: Counter[str] = Counter()
    staged_amount = Decimal("0.00")
    quarantined_amount = Decimal("0.00")

    with transaction(settings) as conn:
        raw_rows = _fetch_unprocessed(conn, "raw_rent_roll", "stg_rent_roll")
        seen_keys: dict[str, set[tuple[Any, ...]]] = defaultdict(set)

        for row in raw_rows:
            payload = row["raw_payload"]
            file_hash = row["file_hash"]
            lineage_id = row["lineage_id"]

            try:
                rec = RentRollRecord.model_validate(payload)
            except ValidationError as exc:
                code, msg = extract_error_code_and_message(exc)
                parsed_amt = parse_currency_safe(payload.get("amount"))
                quarantine_rows.append(
                    (
                        uuid.uuid4(),
                        lineage_id,
                        file_hash,
                        "bronze.raw_rent_roll",
                        Jsonb(payload),
                        parsed_amt,
                        code,
                        msg,
                    )
                )
                error_counts[code] += 1
                quarantined_amount += parsed_amt
                continue

            key = rec.dedupe_key()
            if key in seen_keys[file_hash]:
                quarantine_rows.append(
                    (
                        uuid.uuid4(),
                        lineage_id,
                        file_hash,
                        "bronze.raw_rent_roll",
                        Jsonb(payload),
                        rec.amount,
                        "DUPLICATE_RECORD",
                        f"Duplicate rent roll charge for {rec.tenant_id} on {rec.charge_date}",
                    )
                )
                error_counts["DUPLICATE_RECORD"] += 1
                quarantined_amount += rec.amount
                continue

            seen_keys[file_hash].add(key)
            staged_rows.append(
                (
                    lineage_id,
                    file_hash,
                    rec.property_id,
                    rec.unit_number,
                    rec.tenant_id,
                    rec.tenant_name,
                    rec.charge_date,
                    rec.charge_category,
                    rec.amount,
                )
            )
            staged_amount += rec.amount

        if staged_rows:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO silver.stg_rent_roll (
                        lineage_id, file_hash, property_id, unit_number,
                        tenant_id, tenant_name, charge_date, charge_category, amount
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
                    """,
                    staged_rows,
                )
        _insert_quarantine_rows(conn, quarantine_rows)

    metrics = SilverSourceMetrics(
        source_table="bronze.raw_rent_roll",
        rows_scanned=len(raw_rows),
        rows_staged=len(staged_rows),
        rows_quarantined=len(quarantine_rows),
        staged_amount=staged_amount,
        quarantined_amount=quarantined_amount,
        error_breakdown=dict(error_counts),
    )
    log.info(
        "silver_source_processed",
        source_table=metrics.source_table,
        rows_scanned=metrics.rows_scanned,
        rows_staged=metrics.rows_staged,
        rows_quarantined=metrics.rows_quarantined,
        staged_amount=str(metrics.staged_amount),
        quarantined_amount=str(metrics.quarantined_amount),
        error_breakdown=metrics.error_breakdown,
    )
    return metrics


def process_expenses(settings: Settings | None = None) -> SilverSourceMetrics:
    """Validate Bronze expense rows into silver.stg_expenses or quarantine."""
    staged_rows: list[tuple[Any, ...]] = []
    quarantine_rows: list[tuple[Any, ...]] = []
    error_counts: Counter[str] = Counter()
    staged_amount = Decimal("0.00")
    quarantined_amount = Decimal("0.00")

    with transaction(settings) as conn:
        raw_rows = _fetch_unprocessed(conn, "raw_expenses", "stg_expenses")

        for row in raw_rows:
            payload = row["raw_payload"]
            file_hash = row["file_hash"]
            lineage_id = row["lineage_id"]

            non_data = classify_expense_non_data_row(payload)
            if non_data is not None:
                code, msg = non_data
                parsed_amt = parse_currency_safe(payload.get("amount"))
                quarantine_rows.append(
                    (
                        uuid.uuid4(),
                        lineage_id,
                        file_hash,
                        "bronze.raw_expenses",
                        Jsonb(payload),
                        parsed_amt,
                        code,
                        msg,
                    )
                )
                error_counts[code] += 1
                quarantined_amount += parsed_amt
                continue

            try:
                rec = ExpenseRecord.model_validate(payload)
            except ValidationError as exc:
                code, msg = extract_error_code_and_message(exc)
                parsed_amt = parse_currency_safe(payload.get("amount"))
                quarantine_rows.append(
                    (
                        uuid.uuid4(),
                        lineage_id,
                        file_hash,
                        "bronze.raw_expenses",
                        Jsonb(payload),
                        parsed_amt,
                        code,
                        msg,
                    )
                )
                error_counts[code] += 1
                quarantined_amount += parsed_amt
                continue

            staged_rows.append(
                (
                    lineage_id,
                    file_hash,
                    rec.property_id,
                    rec.vendor_name,
                    rec.expense_date,
                    rec.category,
                    rec.description,
                    rec.amount,
                )
            )
            staged_amount += rec.amount

        if staged_rows:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO silver.stg_expenses (
                        lineage_id, file_hash, property_id, vendor_name,
                        expense_date, category, description, amount
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s);
                    """,
                    staged_rows,
                )
        _insert_quarantine_rows(conn, quarantine_rows)

    metrics = SilverSourceMetrics(
        source_table="bronze.raw_expenses",
        rows_scanned=len(raw_rows),
        rows_staged=len(staged_rows),
        rows_quarantined=len(quarantine_rows),
        staged_amount=staged_amount,
        quarantined_amount=quarantined_amount,
        error_breakdown=dict(error_counts),
    )
    log.info(
        "silver_source_processed",
        source_table=metrics.source_table,
        rows_scanned=metrics.rows_scanned,
        rows_staged=metrics.rows_staged,
        rows_quarantined=metrics.rows_quarantined,
        staged_amount=str(metrics.staged_amount),
        quarantined_amount=str(metrics.quarantined_amount),
        error_breakdown=metrics.error_breakdown,
    )
    return metrics


def process_invoices(settings: Settings | None = None) -> SilverSourceMetrics:
    """Validate Bronze PDF invoice line items and enforce invoice header-total reconciliation."""
    staged_rows: list[tuple[Any, ...]] = []
    quarantine_rows: list[tuple[Any, ...]] = []
    error_counts: Counter[str] = Counter()
    staged_amount = Decimal("0.00")
    quarantined_amount = Decimal("0.00")

    with transaction(settings) as conn:
        raw_rows = _fetch_unprocessed(conn, "raw_invoices", "stg_invoices")

        grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for row in raw_rows:
            inv_num = str(row["raw_payload"].get("invoice_number") or "").strip()
            grouped[(row["file_hash"], inv_num)].append(row)

        for (file_hash, inv_num), inv_rows in grouped.items():
            valid_lines: list[tuple[dict[str, Any], InvoiceLineRecord]] = []
            has_invalid_line = False

            for row in inv_rows:
                payload = row["raw_payload"]
                try:
                    rec = InvoiceLineRecord.model_validate(payload)
                    valid_lines.append((row, rec))
                except ValidationError as exc:
                    has_invalid_line = True
                    code, msg = extract_error_code_and_message(exc)
                    parsed_amt = parse_currency_safe(payload.get("line_amount"))
                    quarantine_rows.append(
                        (
                            uuid.uuid4(),
                            row["lineage_id"],
                            file_hash,
                            "bronze.raw_invoices",
                            Jsonb(payload),
                            parsed_amt,
                            code,
                            msg,
                        )
                    )
                    error_counts[code] += 1
                    quarantined_amount += parsed_amt

            if not valid_lines:
                continue

            line_sum = sum((rec.line_amount for _, rec in valid_lines), Decimal("0.00"))
            header_total = valid_lines[0][1].header_total

            if has_invalid_line or line_sum != header_total:
                msg = (
                    f"Invoice {inv_num} line items sum ({line_sum:.2f}) "
                    f"does not match header total ({header_total:.2f})"
                )
                for row, rec in valid_lines:
                    quarantine_rows.append(
                        (
                            uuid.uuid4(),
                            row["lineage_id"],
                            file_hash,
                            "bronze.raw_invoices",
                            Jsonb(row["raw_payload"]),
                            rec.line_amount,
                            "INVOICE_TOTAL_MISMATCH",
                            msg,
                        )
                    )
                    error_counts["INVOICE_TOTAL_MISMATCH"] += 1
                    quarantined_amount += rec.line_amount
                continue

            for row, rec in valid_lines:
                staged_rows.append(
                    (
                        row["lineage_id"],
                        file_hash,
                        rec.invoice_number,
                        rec.property_id,
                        rec.vendor_name,
                        rec.invoice_date,
                        rec.category,
                        rec.line_description,
                        rec.line_amount,
                        rec.header_total,
                    )
                )
                staged_amount += rec.line_amount

        if staged_rows:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO silver.stg_invoices (
                        lineage_id, file_hash, invoice_number, property_id,
                        vendor_name, invoice_date, category, line_description,
                        line_amount, header_total
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                    """,
                    staged_rows,
                )
        _insert_quarantine_rows(conn, quarantine_rows)

    metrics = SilverSourceMetrics(
        source_table="bronze.raw_invoices",
        rows_scanned=len(raw_rows),
        rows_staged=len(staged_rows),
        rows_quarantined=len(quarantine_rows),
        staged_amount=staged_amount,
        quarantined_amount=quarantined_amount,
        error_breakdown=dict(error_counts),
    )
    log.info(
        "silver_source_processed",
        source_table=metrics.source_table,
        rows_scanned=metrics.rows_scanned,
        rows_staged=metrics.rows_staged,
        rows_quarantined=metrics.rows_quarantined,
        staged_amount=str(metrics.staged_amount),
        quarantined_amount=str(metrics.quarantined_amount),
        error_breakdown=metrics.error_breakdown,
    )
    return metrics


def process_lease_schedules(settings: Settings | None = None) -> SilverSourceMetrics:
    """Validate Bronze PDF lease schedules into silver.stg_lease_schedules or quarantine."""
    staged_rows: list[tuple[Any, ...]] = []
    quarantine_rows: list[tuple[Any, ...]] = []
    error_counts: Counter[str] = Counter()
    staged_amount = Decimal("0.00")
    quarantined_amount = Decimal("0.00")

    with transaction(settings) as conn:
        raw_rows = _fetch_unprocessed(conn, "raw_lease_schedules", "stg_lease_schedules")

        for row in raw_rows:
            payload = row["raw_payload"]
            file_hash = row["file_hash"]
            lineage_id = row["lineage_id"]

            try:
                rec = LeaseScheduleRecord.model_validate(payload)
            except ValidationError as exc:
                code, msg = extract_error_code_and_message(exc)
                parsed_amt = parse_currency_safe(payload.get("monthly_base_rent"))
                quarantine_rows.append(
                    (
                        uuid.uuid4(),
                        lineage_id,
                        file_hash,
                        "bronze.raw_lease_schedules",
                        Jsonb(payload),
                        parsed_amt,
                        code,
                        msg,
                    )
                )
                error_counts[code] += 1
                quarantined_amount += parsed_amt
                continue

            staged_rows.append(
                (
                    lineage_id,
                    file_hash,
                    rec.tenant_id,
                    rec.tenant_name,
                    rec.property_id,
                    rec.unit_number,
                    rec.lease_start_date,
                    rec.lease_end_date,
                    rec.monthly_base_rent,
                    rec.escalation_rate,
                )
            )
            staged_amount += rec.monthly_base_rent

        if staged_rows:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO silver.stg_lease_schedules (
                        lineage_id, file_hash, tenant_id, tenant_name, property_id,
                        unit_number, lease_start_date, lease_end_date,
                        monthly_base_rent, escalation_rate
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                    """,
                    staged_rows,
                )
        _insert_quarantine_rows(conn, quarantine_rows)

    metrics = SilverSourceMetrics(
        source_table="bronze.raw_lease_schedules",
        rows_scanned=len(raw_rows),
        rows_staged=len(staged_rows),
        rows_quarantined=len(quarantine_rows),
        staged_amount=staged_amount,
        quarantined_amount=quarantined_amount,
        error_breakdown=dict(error_counts),
    )
    log.info(
        "silver_source_processed",
        source_table=metrics.source_table,
        rows_scanned=metrics.rows_scanned,
        rows_staged=metrics.rows_staged,
        rows_quarantined=metrics.rows_quarantined,
        staged_amount=str(metrics.staged_amount),
        quarantined_amount=str(metrics.quarantined_amount),
        error_breakdown=metrics.error_breakdown,
    )
    return metrics


def process_all_silver(settings: Settings | None = None) -> list[SilverSourceMetrics]:
    """Process all unprocessed Bronze records across all 4 sources into Silver."""
    cfg = settings or get_settings()
    return [
        process_rent_roll(cfg),
        process_expenses(cfg),
        process_invoices(cfg),
        process_lease_schedules(cfg),
    ]

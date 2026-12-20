# Auditable Real Estate Data Ingestion & Reconciliation Engine

A reproducible, containerized **Medallion data pipeline (Bronze → Silver → Gold)** for real estate financial operations, engineered with **Python 3.11**, **PostgreSQL 16**, **Pydantic v2**, **psycopg3**, and **dbt Core**.

Every monetary value is processed using exact fixed-point arithmetic (`Decimal` / `NUMERIC(18,2)` — never floating-point), every file is guarded by **SHA-256 hash idempotency**, every anomalous record is routed to a typed **quarantine ledger** with structured error codes, and an independent **dbt Core mathematical balance proof** enforces zero cent-level and row-level variance across the entire warehouse.

---

## Architecture Overview

```mermaid
flowchart LR
    subgraph Sources["Simulated Messy Sources (data/raw/)"]
        CSV["PMS Rent Roll (.csv)"]
        XLSX["Expense & Utility Tracker (.xlsx)"]
        PDF["Vendor Invoices & Lease Schedules (.pdf)"]
    end

    subgraph Python["Python Ingestion & Validation (Docker: pipeline)"]
        GEN["Deterministic Data Generator"]
        EXT["SHA-256 Manifest + Extractors"]
        VAL["Pydantic v2 Validator & Quarantine Router"]
    end

    subgraph PG["PostgreSQL 16 (Docker: postgres)"]
        subgraph Bronze["bronze schema (Immutable Raw)"]
            MAN["ingestion_manifest"]
            BR["raw_rent_roll / raw_expenses / raw_invoices / raw_lease_schedules"]
        end
        subgraph Silver["silver schema (Typed & Quarantined)"]
            STG["stg_rent_roll / stg_expenses / stg_invoices / stg_lease_schedules"]
            QUAR["quarantine_records"]
        end
        subgraph Gold["gold schema (dbt Core Star Schema & Audit)"]
            DIM["dim_property / dim_tenant / dim_date"]
            FACT["fact_financial_transactions"]
            AUDIT["mart_reconciliation_audit"]
        end
    end

    GEN -.-> Sources
    Sources --> EXT --> Bronze
    Bronze --> VAL --> Silver
    Silver -->|"dbt build"| Gold
    Bronze -->|"Independent SQL Control Totals"| AUDIT
    QUAR -->|"Quarantined Totals"| AUDIT
    FACT -->|"Gold Fact Totals"| AUDIT
    DIM -->|"Lease Reference Totals"| AUDIT
```

---

## Gold Star Schema & Audit Lineage ERD

```mermaid
erDiagram
    bronze_ingestion_manifest ||--o{ bronze_raw_tables : "file_hash"
    bronze_raw_tables ||--o| gold_fact_financial_transactions : "lineage_id"
    bronze_raw_tables ||--o| silver_quarantine_records : "lineage_id"
    gold_dim_property ||--o{ gold_fact_financial_transactions : "property_key"
    gold_dim_tenant ||--o{ gold_fact_financial_transactions : "tenant_key (nullable)"
    gold_dim_date ||--o{ gold_fact_financial_transactions : "date_key"
    bronze_ingestion_manifest ||--|| gold_mart_reconciliation_audit : "file_hash"

    bronze_ingestion_manifest {
        char64 file_hash PK
        text source_file_name
        text source_type
        text status
        int rows_extracted
    }

    gold_dim_property {
        text property_key PK
        text property_id
        text property_name
        text property_type
        text region
        int total_units
    }

    gold_dim_tenant {
        text tenant_key PK
        text tenant_id
        text tenant_name
        date lease_start_date
        date lease_end_date
        numeric monthly_base_rent
        numeric escalation_rate
    }

    gold_dim_date {
        int date_key PK
        date full_date
        int year
        int quarter
        int month
        text month_name
    }

    gold_fact_financial_transactions {
        text transaction_id PK
        uuid lineage_id UK
        char64 file_hash FK
        text property_key FK
        text tenant_key FK
        int date_key FK
        text transaction_type
        text category
        text source_system
        numeric amount
        numeric signed_amount
    }

    gold_mart_reconciliation_audit {
        char64 file_hash PK
        text source_file_name
        text source_type
        bigint bronze_row_count
        bigint silver_quarantined_row_count
        bigint gold_row_count
        bigint row_count_variance
        numeric bronze_raw_total
        numeric silver_quarantined_total
        numeric gold_total
        numeric amount_variance
        text reconciliation_status
    }
```

---

## Quickstart (One-Command Docker Workflow)

Prerequisites: **Docker Desktop** (or Docker Engine with Compose v2). No local Python or PostgreSQL installation required.

```bash
# 1. Copy default local environment config (optional; safe defaults are built in)
cp .env.example .env

# 2. Boot PostgreSQL 16 and initialize bronze / silver / gold schemas
docker compose up -d postgres

# 3. Run the entire pipeline: generate -> ingest (Bronze + Silver) -> dbt build -> audit report
docker compose run --rm pipeline run-all
```

### Additional Commands

| Command | Purpose |
| :--- | :--- |
| `docker compose run --rm pipeline healthcheck` | Verify Postgres connectivity and all Medallion schemas/tables |
| `docker compose run --rm pipeline generate` | Generate deterministic messy CSV, XLSX, and PDF files in `data/raw/` |
| `docker compose run --rm pipeline ingest` | Idempotent Bronze + Silver ingestion (skips already-ingested file hashes) |
| `docker compose run --rm pipeline ingest --force-reload` | Transactional reverse-FK purge and full reload of all files |
| `docker compose run --rm pipeline transform` | Run `dbt build` (seeds, Gold star schema, 56 schema & reconciliation tests) |
| `docker compose run --rm pipeline audit-report` | Print the Gold reconciliation audit table |
| `docker compose run --rm pipeline test` | Run all 41 unit & E2E integration tests (including tampering detection) |
| `docker compose down -v` | Cleanly destroy containers and database volume for a fresh reset |

All shortcuts are also available via `Makefile` (e.g., `make up`, `make run-all`, `make force-reload`, `make test`).

---

## Automated Mathematical Balance Proof

`gold.mart_reconciliation_audit` independently parses raw Bronze JSONB strings in PostgreSQL using the `parse_currency` dbt macro (with zero dependency on Python's Silver layer) and enforces:

- **Monetary Proof**: `bronze_raw_total == silver_quarantined_total + gold_total` (`amount_variance = 0.00`)
- **Row Count Proof**: `bronze_row_count == silver_quarantined_row_count + gold_row_count` (`row_count_variance = 0`)

The singular dbt test `assert_zero_reconciliation_variance.sql` automatically fails `dbt build` if **any** ingested file has a non-zero monetary or row variance.

### Sample Pipeline Output (`pipeline run-all`)

```text
2026-12-20T14:05:41.164324Z [info     ] bronze_file_loaded             action=RELOADED file_hash=5ed66e4c4c80 rows_extracted=37 source_file_name=expense_utility_tracker_2026_q1.xlsx source_type=expenses
2026-12-20T14:05:41.270526Z [info     ] bronze_file_loaded             action=RELOADED file_hash=1c204df9e868 rows_extracted=16 source_file_name=lease_schedules_2026.pdf source_type=lease_schedules
2026-12-20T14:05:41.297329Z [info     ] bronze_file_loaded             action=RELOADED file_hash=53848c82f7d2 rows_extracted=67 source_file_name=pms_rent_roll_2026_q1.csv source_type=rent_roll
2026-12-20T14:05:41.384171Z [info     ] bronze_file_loaded             action=RELOADED file_hash=50336db7a6ea rows_extracted=9 source_file_name=vendor_invoices_2026_q1.pdf source_type=invoices
2026-12-20T14:05:41.411395Z [info     ] silver_source_processed        error_breakdown={'DUPLICATE_RECORD': 2, 'MISSING_TENANT_ID': 2, 'INVALID_AMOUNT': 2, 'UNKNOWN_PROPERTY': 1} quarantined_amount=9800.00 rows_quarantined=7 rows_scanned=67 rows_staged=60 source_table=bronze.raw_rent_roll staged_amount=276951.00
2026-12-20T14:05:41.427286Z [info     ] silver_source_processed        error_breakdown={'EMBEDDED_SUBTOTAL': 3, 'TRAILING_NOTE': 2, 'UNKNOWN_PROPERTY': 1, 'INVALID_AMOUNT': 1} quarantined_amount=72066.25 rows_quarantined=7 rows_scanned=37 rows_staged=30 source_table=bronze.raw_expenses staged_amount=61888.75
2026-12-20T14:05:41.434514Z [info     ] silver_source_processed        error_breakdown={'INVOICE_TOTAL_MISMATCH': 2} quarantined_amount=3450.00 rows_quarantined=2 rows_scanned=9 rows_staged=7 source_table=bronze.raw_invoices staged_amount=14025.50
2026-12-20T14:05:41.442447Z [info     ] silver_source_processed        error_breakdown={'UNKNOWN_PROPERTY': 1} quarantined_amount=1500.00 rows_quarantined=1 rows_scanned=16 rows_staged=15 source_table=bronze.raw_lease_schedules staged_amount=91430.00

=== GOLD RECONCILIATION AUDIT REPORT ===
+--------------------------------------+-----------------+--------+------+------+--------+--------------+------------+-------------+--------+----------+
| Source File                          | Type            | Bronze | Quar | Gold | RowVar | Bronze Total | Quar Total | Gold Total  | AmtVar | Status   |
+--------------------------------------+-----------------+--------+------+------+--------+--------------+------------+-------------+--------+----------+
| expense_utility_tracker_2026_q1.xlsx | expenses        | 37     | 7    | 30   | 0      | $133,955.00  | $72,066.25 | $61,888.75  | $0.00  | BALANCED |
| vendor_invoices_2026_q1.pdf          | invoices        | 9      | 2    | 7    | 0      | $17,475.50   | $3,450.00  | $14,025.50  | $0.00  | BALANCED |
| lease_schedules_2026.pdf             | lease_schedules | 16     | 1    | 15   | 0      | $92,930.00   | $1,500.00  | $91,430.00  | $0.00  | BALANCED |
| pms_rent_roll_2026_q1.csv            | rent_roll       | 67     | 7    | 60   | 0      | $286,751.00  | $9,800.00  | $276,951.00 | $0.00  | BALANCED |
+--------------------------------------+-----------------+--------+------+------+--------+--------------+------------+-------------+--------+----------+
```

---

## Sample Auditor SQL Queries

Connect to PostgreSQL via `docker compose exec postgres psql -U reconcile_user -d reconciliation_engine`:

### 1. Trace Any Gold Fact Transaction Back to Exact Excel Sheet/Row or PDF Page

```sql
-- Trace Excel expense transactions to exact workbook tab & row number
SELECT
    f.transaction_id,
    p.property_id,
    f.category,
    f.amount,
    e.source_file_name,
    e.sheet_name,
    e.source_row_number AS excel_row,
    LEFT(m.file_hash, 12) AS sha256_prefix
FROM gold.fact_financial_transactions f
JOIN gold.dim_property p ON p.property_key = f.property_key
JOIN bronze.raw_expenses e ON e.lineage_id = f.lineage_id
JOIN bronze.ingestion_manifest m ON m.file_hash = e.file_hash
ORDER BY e.sheet_name, e.source_row_number
LIMIT 10;

-- Trace PDF vendor invoice line items to exact PDF page & line number
SELECT
    f.transaction_id,
    i.raw_payload ->> 'invoice_number' AS invoice_number,
    f.amount,
    i.source_file_name,
    i.pdf_page_number,
    i.source_row_number AS line_index
FROM gold.fact_financial_transactions f
JOIN bronze.raw_invoices i ON i.lineage_id = f.lineage_id
ORDER BY i.pdf_page_number, i.source_row_number;
```

### 2. Inspect Quarantined Anomalies by Error Code

```sql
SELECT
    source_table,
    error_code,
    COUNT(*) AS quarantined_rows,
    SUM(parsed_amount) AS quarantined_amount
FROM silver.quarantine_records
GROUP BY source_table, error_code
ORDER BY source_table, error_code;
```

### 3. Property-Level Net Operating Income (NOI) Summary

```sql
SELECT
    p.property_id,
    p.property_name,
    p.property_type,
    SUM(CASE WHEN f.transaction_type = 'Revenue' THEN f.amount ELSE 0 END) AS gross_revenue,
    SUM(CASE WHEN f.transaction_type = 'Expense' THEN f.amount ELSE 0 END) AS total_expenses,
    SUM(f.signed_amount) AS net_operating_income
FROM gold.fact_financial_transactions f
JOIN gold.dim_property p ON p.property_key = f.property_key
GROUP BY p.property_id, p.property_name, p.property_type
ORDER BY net_operating_income DESC;
```

---

## Delivery Milestones

- [x] **Step 0**: Repository initialization (`.gitignore`, `.env.example`, `README.md` skeleton)
- [x] **Step 1**: Docker Compose infrastructure & PostgreSQL Medallion schemas (`feat/infra-docker-db`)
- [x] **Step 2**: Deterministic messy synthetic data generators (`feat/synthetic-data-generator`)
- [x] **Step 3**: Bronze ingestion & SHA-256 manifest (`feat/bronze-ingestion`)
- [x] **Step 4**: Silver validation & quarantine router (`feat/silver-validation-quarantine`)
- [x] **Step 5**: Gold star schema & dbt reconciliation proof (`feat/gold-dbt-reconciliation`)
- [x] **Step 6**: Unified CLI & E2E audit test suite (`feat/e2e-audit-tests`)
- [x] **Step 7**: Portfolio documentation polish (`main`)

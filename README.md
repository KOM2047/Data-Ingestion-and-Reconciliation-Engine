# Auditable Real Estate Data Ingestion & Reconciliation Engine

A reproducible, containerized **Medallion data pipeline (Bronze → Silver → Gold)** for real estate financial operations, built with **Python**, **PostgreSQL 16**, **Pydantic v2**, and **dbt Core**.

## Key Capabilities

- **Immutable Bronze Layer**: Raw JSONB ingestion with SHA-256 file-hash idempotency (`bronze.ingestion_manifest`) and full source lineage (`lineage_id`, file name, Excel sheet/row, PDF page number).
- **Strict Silver Validation & Quarantine**: Exact `Decimal` / `NUMERIC(18,2)` monetary arithmetic, multi-format date normalization, and Pydantic v2 validation routing anomalous records (duplicates, subtotals, missing IDs, mismatched PDF invoice totals) to `silver.quarantine_records`.
- **Gold Star Schema & Automated Balance Proof**: dbt Core dimensional model (`dim_property`, `dim_tenant`, `dim_date`, `fact_financial_transactions`) paired with `gold.mart_reconciliation_audit` and a singular dbt test enforcing:
  - `bronze_raw_total == silver_quarantined_total + gold_total` (`0.00` variance)
  - `bronze_row_count == silver_quarantined_row_count + gold_row_count` (`0` variance)

## Quickstart (Coming in Step 1+)

```bash
cp .env.example .env
docker compose up -d postgres
docker compose run --rm pipeline run-all
```

## Project Status

- [x] **Step 0**: Repository initialization (`.gitignore`, `.env.example`, `README.md` skeleton)
- [ ] **Step 1**: Docker Compose infrastructure & PostgreSQL schemas (`feat/infra-docker-db`)
- [ ] **Step 2**: Deterministic messy synthetic data generators (`feat/synthetic-data-generator`)
- [ ] **Step 3**: Bronze ingestion & SHA-256 manifest (`feat/bronze-ingestion`)
- [ ] **Step 4**: Silver validation & quarantine router (`feat/silver-validation-quarantine`)
- [ ] **Step 5**: Gold star schema & dbt reconciliation proof (`feat/gold-dbt-reconciliation`)
- [ ] **Step 6**: Unified CLI & E2E audit test suite (`feat/e2e-audit-tests`)
- [ ] **Step 7**: Portfolio documentation polish (`main`)

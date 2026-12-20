-- =============================================================================
-- Auditable Real Estate Data Ingestion & Reconciliation Engine
-- Medallion Schemas: bronze (immutable raw), silver (typed & quarantined), gold (dbt)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS bronze;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;

-- =============================================================================
-- BRONZE SCHEMA: Immutable Source of Truth
-- =============================================================================

CREATE TABLE IF NOT EXISTS bronze.ingestion_manifest (
    file_hash        CHAR(64) PRIMARY KEY,
    source_file_name TEXT NOT NULL,
    source_type      TEXT NOT NULL CHECK (
                         source_type IN ('rent_roll', 'expenses', 'invoices', 'lease_schedules')
                     ),
    file_size_bytes  BIGINT NOT NULL CHECK (file_size_bytes >= 0),
    status           TEXT NOT NULL CHECK (
                         status IN ('PROCESSING', 'COMPLETED', 'FAILED')
                     ),
    rows_extracted   INT NOT NULL DEFAULT 0 CHECK (rows_extracted >= 0),
    ingested_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bronze.raw_rent_roll (
    lineage_id        UUID PRIMARY KEY,
    file_hash         CHAR(64) NOT NULL REFERENCES bronze.ingestion_manifest(file_hash),
    source_file_name  TEXT NOT NULL,
    source_row_number INT NOT NULL,
    raw_payload       JSONB NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bronze.raw_expenses (
    lineage_id        UUID PRIMARY KEY,
    file_hash         CHAR(64) NOT NULL REFERENCES bronze.ingestion_manifest(file_hash),
    source_file_name  TEXT NOT NULL,
    sheet_name        TEXT NOT NULL,
    source_row_number INT NOT NULL,
    raw_payload       JSONB NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bronze.raw_invoices (
    lineage_id        UUID PRIMARY KEY,
    file_hash         CHAR(64) NOT NULL REFERENCES bronze.ingestion_manifest(file_hash),
    source_file_name  TEXT NOT NULL,
    pdf_page_number   INT NOT NULL,
    source_row_number INT NOT NULL,
    raw_payload       JSONB NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bronze.raw_lease_schedules (
    lineage_id        UUID PRIMARY KEY,
    file_hash         CHAR(64) NOT NULL REFERENCES bronze.ingestion_manifest(file_hash),
    source_file_name  TEXT NOT NULL,
    pdf_page_number   INT NOT NULL,
    source_row_number INT NOT NULL,
    raw_payload       JSONB NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_raw_rent_roll_file_hash ON bronze.raw_rent_roll (file_hash);
CREATE INDEX IF NOT EXISTS idx_raw_expenses_file_hash ON bronze.raw_expenses (file_hash);
CREATE INDEX IF NOT EXISTS idx_raw_invoices_file_hash ON bronze.raw_invoices (file_hash);
CREATE INDEX IF NOT EXISTS idx_raw_lease_schedules_file_hash ON bronze.raw_lease_schedules (file_hash);

-- =============================================================================
-- SILVER SCHEMA: Typed Staging & Quarantine
-- =============================================================================

CREATE TABLE IF NOT EXISTS silver.stg_rent_roll (
    lineage_id      UUID PRIMARY KEY REFERENCES bronze.raw_rent_roll(lineage_id),
    file_hash       CHAR(64) NOT NULL REFERENCES bronze.ingestion_manifest(file_hash),
    property_id     TEXT NOT NULL,
    unit_number     TEXT NOT NULL,
    tenant_id       TEXT NOT NULL,
    tenant_name     TEXT NOT NULL,
    charge_date     DATE NOT NULL,
    charge_category TEXT NOT NULL,
    amount          NUMERIC(18,2) NOT NULL,
    processed_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS silver.stg_expenses (
    lineage_id   UUID PRIMARY KEY REFERENCES bronze.raw_expenses(lineage_id),
    file_hash    CHAR(64) NOT NULL REFERENCES bronze.ingestion_manifest(file_hash),
    property_id  TEXT NOT NULL,
    vendor_name  TEXT NOT NULL,
    expense_date DATE NOT NULL,
    category     TEXT NOT NULL,
    description  TEXT,
    amount       NUMERIC(18,2) NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS silver.stg_invoices (
    lineage_id       UUID PRIMARY KEY REFERENCES bronze.raw_invoices(lineage_id),
    file_hash        CHAR(64) NOT NULL REFERENCES bronze.ingestion_manifest(file_hash),
    invoice_number   TEXT NOT NULL,
    property_id      TEXT NOT NULL,
    vendor_name      TEXT NOT NULL,
    invoice_date     DATE NOT NULL,
    category         TEXT NOT NULL,
    line_description TEXT NOT NULL,
    line_amount      NUMERIC(18,2) NOT NULL,
    header_total     NUMERIC(18,2) NOT NULL,
    processed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS silver.stg_lease_schedules (
    lineage_id        UUID PRIMARY KEY REFERENCES bronze.raw_lease_schedules(lineage_id),
    file_hash         CHAR(64) NOT NULL REFERENCES bronze.ingestion_manifest(file_hash),
    tenant_id         TEXT NOT NULL,
    tenant_name       TEXT NOT NULL,
    property_id       TEXT NOT NULL,
    unit_number       TEXT NOT NULL,
    lease_start_date  DATE NOT NULL,
    lease_end_date    DATE NOT NULL,
    monthly_base_rent NUMERIC(18,2) NOT NULL,
    escalation_rate   NUMERIC(6,4) NOT NULL,
    processed_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS silver.quarantine_records (
    quarantine_id  UUID PRIMARY KEY,
    lineage_id     UUID UNIQUE NOT NULL,
    file_hash      CHAR(64) NOT NULL REFERENCES bronze.ingestion_manifest(file_hash),
    source_table   TEXT NOT NULL,
    raw_payload    JSONB NOT NULL,
    parsed_amount  NUMERIC(18,2) NOT NULL DEFAULT 0.00,
    error_code     TEXT NOT NULL,
    error_message  TEXT NOT NULL,
    quarantined_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_stg_rent_roll_file_hash ON silver.stg_rent_roll (file_hash);
CREATE INDEX IF NOT EXISTS idx_stg_expenses_file_hash ON silver.stg_expenses (file_hash);
CREATE INDEX IF NOT EXISTS idx_stg_invoices_file_hash ON silver.stg_invoices (file_hash);
CREATE INDEX IF NOT EXISTS idx_stg_lease_schedules_file_hash ON silver.stg_lease_schedules (file_hash);
CREATE INDEX IF NOT EXISTS idx_quarantine_file_hash ON silver.quarantine_records (file_hash);
CREATE INDEX IF NOT EXISTS idx_quarantine_error_code ON silver.quarantine_records (error_code);

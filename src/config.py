"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings for the pipeline."""

    pghost: str
    pgport: int
    pgdatabase: str
    pguser: str
    pgpassword: str
    data_raw_dir: Path
    dbt_project_dir: Path
    generator_seed: int
    log_level: str
    log_format: str

    @property
    def dsn(self) -> str:
        """PostgreSQL connection string for psycopg3."""
        return (
            f"host={self.pghost} "
            f"port={self.pgport} "
            f"dbname={self.pgdatabase} "
            f"user={self.pguser} "
            f"password={self.pgpassword}"
        )


def get_settings() -> Settings:
    """Load settings from environment variables with safe local defaults."""
    return Settings(
        pghost=os.getenv("PGHOST", "localhost"),
        pgport=int(os.getenv("PGPORT", "5432")),
        pgdatabase=os.getenv("PGDATABASE", "reconciliation_engine"),
        pguser=os.getenv("PGUSER", "reconcile_user"),
        pgpassword=os.getenv("PGPASSWORD", "reconcile_dev_password"),
        data_raw_dir=Path(os.getenv("DATA_RAW_DIR", "data/raw")),
        dbt_project_dir=Path(os.getenv("DBT_PROJECT_DIR", "dbt_project")),
        generator_seed=int(os.getenv("GENERATOR_SEED", "42")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        log_format=os.getenv("LOG_FORMAT", "console").lower(),
    )

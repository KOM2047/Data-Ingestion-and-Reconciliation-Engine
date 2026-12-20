"""Synthetic messy real estate data generator orchestration."""

from __future__ import annotations

from pathlib import Path

from src.generator.expenses_xlsx import generate_expenses_xlsx
from src.generator.invoices_pdf import generate_lease_schedules_pdf, generate_vendor_invoices_pdf
from src.generator.rent_roll_csv import generate_rent_roll_csv


def generate_all_files(output_dir: Path, seed: int = 42) -> dict[str, Path]:
    """Generate all deterministic messy source files into output_dir."""
    return {
        "rent_roll": generate_rent_roll_csv(output_dir=output_dir, seed=seed),
        "expenses": generate_expenses_xlsx(output_dir=output_dir, seed=seed),
        "invoices": generate_vendor_invoices_pdf(output_dir=output_dir),
        "lease_schedules": generate_lease_schedules_pdf(output_dir=output_dir),
    }

"""Command line interface to run the full Medallion pipeline."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from saas_pipeline.bronze import ingest_bronze
from saas_pipeline.config import PipelineConfig
from saas_pipeline.generate_raw import generate_raw_datasets
from saas_pipeline.quality import run_quality_gates
from saas_pipeline.report import export_reports
from saas_pipeline.transforms import run_sql_layer


def run_pipeline(config: PipelineConfig, num_customers: int = 480) -> dict[str, object]:
    """Execute Bronze -> Quality Gate -> Silver -> Gold -> Reports end to end."""
    config.ensure_directories()
    batch_id = datetime.now(UTC).strftime("batch_%Y%m%dT%H%M%SZ")

    raw_counts = generate_raw_datasets(
        output_dir=config.bronze_dir,
        seed=config.seed,
        num_customers=num_customers,
    )

    with duckdb.connect(str(config.warehouse_path)) as con:
        bronze_counts = ingest_bronze(con, config.bronze_dir, batch_id=batch_id)
        quality = run_quality_gates(con)
        silver_scripts = run_sql_layer(con, config.sql_dir / "silver")
        gold_scripts = run_sql_layer(con, config.sql_dir / "gold")
        snapshot = export_reports(con, config.reports_dir, quality)

    return {
        "batch_id": batch_id,
        "raw_counts": raw_counts,
        "bronze_counts": bronze_counts,
        "silver_scripts": silver_scripts,
        "gold_scripts": gold_scripts,
        "snapshot": snapshot,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="saas-pipeline",
        description="Run the B2B SaaS Revenue Medallion Pipeline (Bronze -> Silver -> Gold).",
    )
    parser.add_argument(
        "--customers",
        type=int,
        default=480,
        help="Number of synthetic B2B accounts to generate (default: 480).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for deterministic runs (default: 42).",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Optional project root override.",
    )
    args = parser.parse_args(argv)

    config = PipelineConfig.default(root_dir=args.root, seed=args.seed)
    result = run_pipeline(config, num_customers=args.customers)
    kpis = result["snapshot"]["latest_month_kpis"]
    dq = result["snapshot"]["data_quality"]

    print(f"Batch completed: {result['batch_id']}")
    print(
        f"Latest Month ({kpis['billing_month']}): "
        f"MRR=${kpis['total_mrr_usd']:,.2f} | ARR=${kpis['arr_usd']:,.2f} | "
        f"NRR={kpis['net_revenue_retention_pct']:.2f}% | "
        f"Active={kpis['active_accounts']}"
    )
    print(
        f"Data Quality: {dq['valid_invoices']}/{dq['bronze_invoices']} valid "
        f"({dq['invoice_pass_rate_pct']:.2f}%), {dq['quarantined_invoices']} quarantined"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

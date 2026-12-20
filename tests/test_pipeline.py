"""End-to-end and unit tests for the B2B SaaS Revenue Medallion Pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from saas_pipeline.cli import run_pipeline
from saas_pipeline.config import PipelineConfig


def test_medallion_pipeline_end_to_end(tmp_path: Path) -> None:
    """Verify Bronze ingestion, quarantine isolation, Silver cleaning, and Gold math."""
    repo_root = Path(__file__).resolve().parents[1]
    config = PipelineConfig(
        root_dir=tmp_path,
        data_dir=tmp_path / "data",
        bronze_dir=tmp_path / "data" / "bronze",
        reports_dir=tmp_path / "reports",
        sql_dir=repo_root / "sql",
        warehouse_path=tmp_path / "data" / "warehouse.duckdb",
        seed=42,
    )

    result = run_pipeline(config, num_customers=240)
    dq = result["snapshot"]["data_quality"]

    # 1. Controlled anomalies must be caught and quarantined
    assert dq["duplicate_customers_removed"] == 3
    assert dq["quarantined_invoices"] == 8  # 5 duplicates + 3 corrupted rows
    assert dq["quarantine_breakdown"]["duplicate_invoice_id"] == 5
    assert dq["quarantine_breakdown"]["non_positive_amount"] == 1
    assert dq["quarantine_breakdown"]["null_customer_id"] == 1
    assert dq["quarantine_breakdown"]["orphan_customer_id"] == 1
    assert dq["valid_invoices"] == dq["bronze_invoices"] - dq["quarantined_invoices"]

    # 2. Verify DuckDB schemas and mathematical invariants
    with duckdb.connect(str(config.warehouse_path)) as con:
        # Silver customers deduplicated & normalized
        silver_customers = con.execute("SELECT COUNT(*) FROM silver.customers;").fetchone()[0]
        assert silver_customers == 240

        bad_segments = con.execute(
            "SELECT COUNT(*) FROM silver.customers "
            "WHERE segment NOT IN ('SMB', 'Mid-Market', 'Enterprise');"
        ).fetchone()[0]
        assert bad_segments == 0

        # Silver invoices have zero duplicates, zero non-positive amounts, zero orphans
        dup_invoices = con.execute(
            "SELECT COUNT(*) - COUNT(DISTINCT invoice_id) FROM silver.invoices;"
        ).fetchone()[0]
        assert dup_invoices == 0

        non_pos = con.execute(
            "SELECT COUNT(*) FROM silver.invoices WHERE amount_usd <= 0;"
        ).fetchone()[0]
        assert non_pos == 0

        # Gold monthly MRR covers all 12 months and satisfies MRR waterfall identity
        months = con.execute(
            """
            SELECT
                total_mrr_usd,
                arr_usd,
                new_mrr_usd,
                expansion_mrr_usd,
                contraction_mrr_usd,
                churned_mrr_usd,
                net_new_mrr_usd
            FROM gold.mart_monthly_mrr
            ORDER BY billing_month;
            """
        ).fetchall()
        assert len(months) == 12

        prev_mrr = 0.0
        for row in months:
            total_mrr, arr, new_mrr, exp_mrr, con_mrr, churn_mrr, net_new = row
            assert round(total_mrr * 12, 2) == round(arr, 2)
            assert round(new_mrr + exp_mrr - con_mrr - churn_mrr, 2) == round(net_new, 2)
            assert round(prev_mrr + net_new, 2) == round(total_mrr, 2)
            prev_mrr = total_mrr

        # Gold cohort retention month 0 must always be 100%
        month0_rates = con.execute(
            """
            SELECT DISTINCT logo_retention_pct, mrr_retention_pct
            FROM gold.mart_cohort_retention
            WHERE months_since_signup = 0;
            """
        ).fetchall()
        assert month0_rates == [(100.0, 100.0)]

        # Gold segment economics covers all 3 segments
        segments = con.execute("SELECT COUNT(*) FROM gold.mart_segment_economics;").fetchone()[0]
        assert segments == 3

    # 3. Verify exported report artifacts exist and parse cleanly
    kpi_json = json.loads((config.reports_dir / "kpi_snapshot.json").read_text(encoding="utf-8"))
    assert kpi_json["latest_month_kpis"]["billing_month"] == "2025-12-01"
    assert (config.reports_dir / "quality_report.json").exists()
    assert (config.reports_dir / "executive_summary.md").exists()


def test_pipeline_is_deterministic(tmp_path: Path) -> None:
    """Two runs with the same seed must produce identical headline MRR and quality counts."""
    repo_root = Path(__file__).resolve().parents[1]
    outputs = []
    for label in ("run1", "run2"):
        base = tmp_path / label
        cfg = PipelineConfig(
            root_dir=base,
            data_dir=base / "data",
            bronze_dir=base / "data" / "bronze",
            reports_dir=base / "reports",
            sql_dir=repo_root / "sql",
            warehouse_path=base / "data" / "warehouse.duckdb",
            seed=99,
        )
        res = run_pipeline(cfg, num_customers=120)
        outputs.append(res["snapshot"]["latest_month_kpis"])

    assert outputs[0] == outputs[1]

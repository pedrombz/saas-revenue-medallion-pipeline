"""Executive reporting exports (JSON KPI snapshot + Markdown summary)."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from saas_pipeline.quality import QualitySummary


def export_reports(
    con: duckdb.DuckDBPyConnection,
    reports_dir: Path,
    quality: QualitySummary,
) -> dict[str, object]:
    """Export JSON KPI snapshot, quality report, and Markdown executive brief."""
    reports_dir.mkdir(parents=True, exist_ok=True)

    latest_row = con.execute(
        """
        SELECT
            CAST(billing_month AS VARCHAR) AS billing_month,
            active_accounts,
            total_mrr_usd,
            arr_usd,
            new_mrr_usd,
            expansion_mrr_usd,
            contraction_mrr_usd,
            churned_mrr_usd,
            net_new_mrr_usd,
            net_revenue_retention_pct,
            logo_churn_pct
        FROM gold.mart_monthly_mrr
        ORDER BY billing_month DESC
        LIMIT 1;
        """
    ).fetchone()

    columns = [
        "billing_month",
        "active_accounts",
        "total_mrr_usd",
        "arr_usd",
        "new_mrr_usd",
        "expansion_mrr_usd",
        "contraction_mrr_usd",
        "churned_mrr_usd",
        "net_new_mrr_usd",
        "net_revenue_retention_pct",
        "logo_churn_pct",
    ]
    latest_kpis = dict(zip(columns, latest_row, strict=True))

    segment_rows = con.execute(
        """
        SELECT
            segment,
            total_accounts,
            active_accounts,
            cumulative_churn_pct,
            arpa_usd,
            avg_cac_usd,
            avg_realized_ltv_usd,
            ltv_to_cac_ratio,
            total_revenue_usd
        FROM gold.mart_segment_economics;
        """
    ).fetchall()

    segment_cols = [
        "segment",
        "total_accounts",
        "active_accounts",
        "cumulative_churn_pct",
        "arpa_usd",
        "avg_cac_usd",
        "avg_realized_ltv_usd",
        "ltv_to_cac_ratio",
        "total_revenue_usd",
    ]
    segments = [dict(zip(segment_cols, row, strict=True)) for row in segment_rows]

    snapshot = {
        "latest_month_kpis": latest_kpis,
        "segment_economics": segments,
        "data_quality": quality.to_dict(),
    }

    (reports_dir / "kpi_snapshot.json").write_text(
        json.dumps(snapshot, indent=2), encoding="utf-8"
    )
    (reports_dir / "quality_report.json").write_text(
        json.dumps(quality.to_dict(), indent=2), encoding="utf-8"
    )

    segment_table_lines = [
        "| Segment | Accounts | Active | Churn % | ARPA (USD) | LTV/CAC | Revenue (USD) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in segments:
        segment_table_lines.append(
            f"| {s['segment']} | {s['total_accounts']} | {s['active_accounts']} | "
            f"{s['cumulative_churn_pct']:.2f}% | ${s['arpa_usd']:,.2f} | "
            f"{s['ltv_to_cac_ratio']:.2f}x | ${s['total_revenue_usd']:,.2f} |"
        )

    md_lines = [
        "# B2B SaaS Revenue Executive Summary",
        "",
        f"Latest billing month: **{latest_kpis['billing_month']}**",
        "",
        "## Headline Metrics",
        "",
        f"- **Ending MRR:** ${latest_kpis['total_mrr_usd']:,.2f}",
        f"- **Ending ARR:** ${latest_kpis['arr_usd']:,.2f}",
        f"- **Active Accounts:** {latest_kpis['active_accounts']}",
        f"- **Net Revenue Retention (NRR):** {latest_kpis['net_revenue_retention_pct']:.2f}%",
        f"- **Monthly Logo Churn:** {latest_kpis['logo_churn_pct']:.2f}%",
        "",
        "## Segment Economics",
        "",
        *segment_table_lines,
        "",
        "## Data Quality Gate",
        "",
        f"- **Bronze Invoices Ingested:** {quality.bronze_invoices}",
        f"- **Valid Silver Invoices:** {quality.valid_invoices}",
        f"- **Quarantined Anomalies:** {quality.quarantined_invoices}",
        f"- **Pass Rate:** {quality.invoice_pass_rate_pct:.2f}%",
        "",
    ]

    (reports_dir / "executive_summary.md").write_text("\n".join(md_lines), encoding="utf-8")
    return snapshot

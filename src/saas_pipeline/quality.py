"""Data quality validation gates and quarantine routing."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import duckdb


@dataclass(frozen=True)
class QualitySummary:
    """Structured summary of data quality checks across Bronze tables."""

    bronze_customers: int
    duplicate_customers_removed: int
    bronze_invoices: int
    duplicate_invoices_removed: int
    quarantined_invoices: int
    valid_invoices: int
    invoice_pass_rate_pct: float
    quarantine_breakdown: dict[str, int]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def run_quality_gates(con: duckdb.DuckDBPyConnection) -> QualitySummary:
    """Validate Bronze records and isolate invalid invoices into quarantine schema."""
    con.execute("CREATE SCHEMA IF NOT EXISTS quarantine;")

    con.execute(
        """
        CREATE OR REPLACE TABLE quarantine.invalid_invoices AS
        WITH valid_customers AS (
            SELECT DISTINCT customer_id
            FROM bronze.customers
            WHERE customer_id IS NOT NULL
        ),
        deduped AS (
            SELECT
                *,
                ROW_NUMBER() OVER (PARTITION BY invoice_id ORDER BY _ingested_at) AS _rn
            FROM bronze.invoices
        )
        SELECT
            invoice_id,
            subscription_id,
            customer_id,
            billing_month,
            plan_name,
            amount_usd,
            currency,
            status,
            _batch_id,
            _ingested_at,
            CASE
                WHEN invoice_id IS NULL THEN 'null_invoice_id'
                WHEN customer_id IS NULL THEN 'null_customer_id'
                WHEN amount_usd IS NULL OR amount_usd <= 0 THEN 'non_positive_amount'
                WHEN billing_month IS NULL THEN 'null_billing_month'
                WHEN customer_id NOT IN (SELECT customer_id FROM valid_customers)
                    THEN 'orphan_customer_id'
                WHEN _rn > 1 THEN 'duplicate_invoice_id'
                ELSE NULL
            END AS rejection_reason
        FROM deduped
        WHERE
            invoice_id IS NULL
            OR customer_id IS NULL
            OR amount_usd IS NULL
            OR amount_usd <= 0
            OR billing_month IS NULL
            OR customer_id NOT IN (SELECT customer_id FROM valid_customers)
            OR _rn > 1;
        """
    )

    bronze_customers = int(con.execute("SELECT COUNT(*) FROM bronze.customers;").fetchone()[0])
    distinct_customers = int(
        con.execute(
            "SELECT COUNT(DISTINCT customer_id) "
            "FROM bronze.customers WHERE customer_id IS NOT NULL;"
        ).fetchone()[0]
    )
    bronze_invoices = int(con.execute("SELECT COUNT(*) FROM bronze.invoices;").fetchone()[0])
    quarantined_invoices = int(
        con.execute("SELECT COUNT(*) FROM quarantine.invalid_invoices;").fetchone()[0]
    )

    breakdown_rows = con.execute(
        """
        SELECT rejection_reason, COUNT(*) AS cnt
        FROM quarantine.invalid_invoices
        GROUP BY rejection_reason
        ORDER BY cnt DESC, rejection_reason ASC;
        """
    ).fetchall()
    breakdown = {str(reason): int(cnt) for reason, cnt in breakdown_rows}

    dup_invoices = breakdown.get("duplicate_invoice_id", 0)
    valid_invoices = bronze_invoices - quarantined_invoices
    pass_rate = round((valid_invoices / bronze_invoices) * 100, 2) if bronze_invoices else 100.0

    return QualitySummary(
        bronze_customers=bronze_customers,
        duplicate_customers_removed=bronze_customers - distinct_customers,
        bronze_invoices=bronze_invoices,
        duplicate_invoices_removed=dup_invoices,
        quarantined_invoices=quarantined_invoices,
        valid_invoices=valid_invoices,
        invoice_pass_rate_pct=pass_rate,
        quarantine_breakdown=breakdown,
    )

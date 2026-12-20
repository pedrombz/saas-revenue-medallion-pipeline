CREATE SCHEMA IF NOT EXISTS gold;

CREATE OR REPLACE TABLE gold.mart_segment_economics AS
WITH account_revenue AS (
    SELECT
        c.customer_id,
        c.segment,
        c.region,
        c.acquisition_cost_usd,
        s.status AS subscription_status,
        SUM(i.amount_usd) AS realized_ltv_usd,
        COUNT(DISTINCT i.billing_month) AS billed_months,
        AVG(i.amount_usd) AS avg_monthly_revenue_usd
    FROM silver.customers c
    JOIN silver.subscriptions s
      ON s.customer_id = c.customer_id
    JOIN silver.invoices i
      ON i.customer_id = c.customer_id
    WHERE i.status = 'paid'
    GROUP BY c.customer_id, c.segment, c.region, c.acquisition_cost_usd, s.status
)
SELECT
    segment,
    COUNT(*) AS total_accounts,
    SUM(CASE WHEN subscription_status = 'active' THEN 1 ELSE 0 END) AS active_accounts,
    ROUND(
        (SUM(CASE WHEN subscription_status = 'cancelled' THEN 1 ELSE 0 END)::DOUBLE / COUNT(*)) * 100,
        2
    ) AS cumulative_churn_pct,
    ROUND(AVG(avg_monthly_revenue_usd), 2) AS arpa_usd,
    ROUND(AVG(acquisition_cost_usd), 2) AS avg_cac_usd,
    ROUND(AVG(realized_ltv_usd), 2) AS avg_realized_ltv_usd,
    ROUND(AVG(realized_ltv_usd) / NULLIF(AVG(acquisition_cost_usd), 0), 2) AS ltv_to_cac_ratio,
    ROUND(SUM(realized_ltv_usd), 2) AS total_revenue_usd
FROM account_revenue
GROUP BY segment
ORDER BY total_revenue_usd DESC;

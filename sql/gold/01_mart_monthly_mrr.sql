CREATE SCHEMA IF NOT EXISTS gold;

CREATE OR REPLACE TABLE gold.mart_monthly_mrr AS
WITH customer_monthly AS (
    SELECT
        customer_id,
        billing_month,
        SUM(amount_usd) AS mrr_usd
    FROM silver.invoices
    WHERE status = 'paid'
    GROUP BY customer_id, billing_month
),
months AS (
    SELECT DISTINCT billing_month FROM customer_monthly
),
customer_first_month AS (
    SELECT
        customer_id,
        MIN(billing_month) AS first_month
    FROM customer_monthly
    GROUP BY customer_id
),
grid AS (
    SELECT
        c.customer_id,
        m.billing_month,
        COALESCE(cm.mrr_usd, 0.0) AS curr_mrr
    FROM customer_first_month c
    CROSS JOIN months m
    LEFT JOIN customer_monthly cm
        ON cm.customer_id = c.customer_id
       AND cm.billing_month = m.billing_month
    WHERE m.billing_month >= c.first_month
),
movements AS (
    SELECT
        customer_id,
        billing_month,
        curr_mrr,
        COALESCE(LAG(curr_mrr) OVER (PARTITION BY customer_id ORDER BY billing_month), 0.0) AS prev_mrr
    FROM grid
),
classified AS (
    SELECT
        billing_month,
        customer_id,
        curr_mrr,
        prev_mrr,
        CASE WHEN prev_mrr = 0 AND curr_mrr > 0 THEN curr_mrr ELSE 0.0 END AS new_mrr_usd,
        CASE WHEN prev_mrr > 0 AND curr_mrr > prev_mrr THEN curr_mrr - prev_mrr ELSE 0.0 END AS expansion_mrr_usd,
        CASE WHEN prev_mrr > 0 AND curr_mrr > 0 AND curr_mrr < prev_mrr THEN prev_mrr - curr_mrr ELSE 0.0 END AS contraction_mrr_usd,
        CASE WHEN prev_mrr > 0 AND curr_mrr = 0 THEN prev_mrr ELSE 0.0 END AS churned_mrr_usd,
        CASE WHEN prev_mrr > 0 AND curr_mrr = 0 THEN 1 ELSE 0 END AS is_churned_logo,
        CASE WHEN prev_mrr > 0 THEN 1 ELSE 0 END AS was_active_prev,
        CASE WHEN curr_mrr > 0 THEN 1 ELSE 0 END AS is_active_curr
    FROM movements
)
SELECT
    billing_month,
    SUM(is_active_curr) AS active_accounts,
    ROUND(SUM(curr_mrr), 2) AS total_mrr_usd,
    ROUND(SUM(curr_mrr) * 12, 2) AS arr_usd,
    ROUND(SUM(new_mrr_usd), 2) AS new_mrr_usd,
    ROUND(SUM(expansion_mrr_usd), 2) AS expansion_mrr_usd,
    ROUND(SUM(contraction_mrr_usd), 2) AS contraction_mrr_usd,
    ROUND(SUM(churned_mrr_usd), 2) AS churned_mrr_usd,
    ROUND(
        SUM(new_mrr_usd) + SUM(expansion_mrr_usd) - SUM(contraction_mrr_usd) - SUM(churned_mrr_usd),
        2
    ) AS net_new_mrr_usd,
    CASE
        WHEN SUM(prev_mrr) > 0
        THEN ROUND(
            ((SUM(prev_mrr) + SUM(expansion_mrr_usd) - SUM(contraction_mrr_usd) - SUM(churned_mrr_usd))
            / SUM(prev_mrr)) * 100,
            2
        )
        ELSE NULL
    END AS net_revenue_retention_pct,
    CASE
        WHEN SUM(was_active_prev) > 0
        THEN ROUND((SUM(is_churned_logo)::DOUBLE / SUM(was_active_prev)) * 100, 2)
        ELSE 0.0
    END AS logo_churn_pct
FROM classified
GROUP BY billing_month
ORDER BY billing_month;

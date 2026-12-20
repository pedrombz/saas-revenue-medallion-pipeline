CREATE SCHEMA IF NOT EXISTS gold;

CREATE OR REPLACE TABLE gold.mart_cohort_retention AS
WITH cohort_base AS (
    SELECT
        c.customer_id,
        DATE_TRUNC('month', c.signup_date)::DATE AS cohort_month,
        i.billing_month,
        DATE_DIFF('month', DATE_TRUNC('month', c.signup_date)::DATE, i.billing_month) AS months_since_signup,
        i.amount_usd
    FROM silver.customers c
    JOIN silver.invoices i
      ON i.customer_id = c.customer_id
    WHERE i.status = 'paid'
),
cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(DISTINCT customer_id) AS cohort_accounts,
        SUM(amount_usd) AS cohort_initial_mrr_usd
    FROM cohort_base
    WHERE months_since_signup = 0
    GROUP BY cohort_month
)
SELECT
    b.cohort_month,
    b.months_since_signup,
    s.cohort_accounts,
    COUNT(DISTINCT b.customer_id) AS retained_accounts,
    ROUND((COUNT(DISTINCT b.customer_id)::DOUBLE / s.cohort_accounts) * 100, 2) AS logo_retention_pct,
    ROUND(SUM(b.amount_usd), 2) AS retained_mrr_usd,
    ROUND((SUM(b.amount_usd) / s.cohort_initial_mrr_usd) * 100, 2) AS mrr_retention_pct
FROM cohort_base b
JOIN cohort_sizes s
  ON s.cohort_month = b.cohort_month
GROUP BY b.cohort_month, b.months_since_signup, s.cohort_accounts, s.cohort_initial_mrr_usd
ORDER BY b.cohort_month, b.months_since_signup;

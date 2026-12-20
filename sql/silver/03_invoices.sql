CREATE SCHEMA IF NOT EXISTS silver;

CREATE OR REPLACE TABLE silver.invoices AS
WITH ranked AS (
    SELECT
        TRIM(invoice_id) AS invoice_id,
        TRIM(subscription_id) AS subscription_id,
        TRIM(customer_id) AS customer_id,
        CAST(billing_month AS DATE) AS billing_month,
        CASE LOWER(TRIM(plan_name))
            WHEN 'starter' THEN 'Starter'
            WHEN 'growth' THEN 'Growth'
            WHEN 'scale' THEN 'Scale'
            ELSE TRIM(plan_name)
        END AS plan_name,
        CAST(amount_usd AS DOUBLE) AS amount_usd,
        UPPER(TRIM(currency)) AS currency,
        LOWER(TRIM(status)) AS status,
        ROW_NUMBER() OVER (PARTITION BY TRIM(invoice_id) ORDER BY _ingested_at) AS _rn
    FROM bronze.invoices
    WHERE invoice_id IS NOT NULL
      AND customer_id IS NOT NULL
      AND billing_month IS NOT NULL
      AND amount_usd IS NOT NULL
      AND amount_usd > 0
      AND TRIM(customer_id) IN (SELECT customer_id FROM silver.customers)
)
SELECT
    invoice_id,
    subscription_id,
    customer_id,
    billing_month,
    plan_name,
    amount_usd,
    currency,
    status
FROM ranked
WHERE _rn = 1;

CREATE SCHEMA IF NOT EXISTS silver;

CREATE OR REPLACE TABLE silver.subscriptions AS
WITH ranked AS (
    SELECT
        TRIM(subscription_id) AS subscription_id,
        TRIM(customer_id) AS customer_id,
        CASE LOWER(TRIM(initial_plan))
            WHEN 'starter' THEN 'Starter'
            WHEN 'growth' THEN 'Growth'
            WHEN 'scale' THEN 'Scale'
            ELSE TRIM(initial_plan)
        END AS initial_plan,
        CASE LOWER(TRIM(current_plan))
            WHEN 'starter' THEN 'Starter'
            WHEN 'growth' THEN 'Growth'
            WHEN 'scale' THEN 'Scale'
            ELSE TRIM(current_plan)
        END AS current_plan,
        CAST(start_date AS DATE) AS start_date,
        TRY_CAST(cancelled_date AS DATE) AS cancelled_date,
        LOWER(TRIM(status)) AS status,
        ROW_NUMBER() OVER (PARTITION BY TRIM(subscription_id) ORDER BY _ingested_at) AS _rn
    FROM bronze.subscriptions
    WHERE subscription_id IS NOT NULL
      AND customer_id IN (SELECT customer_id FROM silver.customers)
)
SELECT
    subscription_id,
    customer_id,
    initial_plan,
    current_plan,
    start_date,
    cancelled_date,
    status
FROM ranked
WHERE _rn = 1;

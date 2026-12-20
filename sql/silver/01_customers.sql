CREATE SCHEMA IF NOT EXISTS silver;

CREATE OR REPLACE TABLE silver.customers AS
WITH ranked AS (
    SELECT
        TRIM(customer_id) AS customer_id,
        TRIM(company_name) AS company_name,
        CASE LOWER(TRIM(segment))
            WHEN 'smb' THEN 'SMB'
            WHEN 'mid-market' THEN 'Mid-Market'
            WHEN 'enterprise' THEN 'Enterprise'
            ELSE 'Other'
        END AS segment,
        UPPER(TRIM(region)) AS region,
        CAST(signup_date AS DATE) AS signup_date,
        CAST(acquisition_cost_usd AS DOUBLE) AS acquisition_cost_usd,
        ROW_NUMBER() OVER (PARTITION BY TRIM(customer_id) ORDER BY _ingested_at) AS _rn
    FROM bronze.customers
    WHERE customer_id IS NOT NULL
)
SELECT
    customer_id,
    company_name,
    segment,
    region,
    signup_date,
    acquisition_cost_usd
FROM ranked
WHERE _rn = 1;

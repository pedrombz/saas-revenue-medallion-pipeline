# B2B SaaS Revenue Medallion Pipeline

![Python](https://img.shields.io/badge/Python-3.11%2B-161B22?style=flat-square&logo=python&logoColor=4B9CE2)
![DuckDB](https://img.shields.io/badge/DuckDB-SQL_Engine-161B22?style=flat-square&logo=duckdb&logoColor=FFF000)
![Pytest](https://img.shields.io/badge/Pytest-Verified-161B22?style=flat-square&logo=pytest&logoColor=0A9EDC)
![License](https://img.shields.io/badge/License-MIT-161B22?style=flat-square)

End to end Analytics Engineering and Data Engineering pipeline modeling B2B SaaS subscription revenue with **Medallion Architecture (Bronze, Silver, Gold)**, **DuckDB**, **SQL**, and automated **Data Quality Quarantine Gates**.

<p align="center">
  <img src="./docs/architecture.png" alt="B2B SaaS Revenue Medallion Architecture" width="100%" />
</p>

## Why This Project

Subscription analytics breaks quickly when raw billing exports contain duplicate invoice IDs, inconsistent casing, negative amounts, or orphan foreign keys. This repository implements a reproducible, SQL driven warehouse workflow that isolates bad records before they ever reach executive revenue marts.

## Architecture Overview

1. **Bronze Layer (`src/saas_pipeline/bronze.py`)**
   - Ingests raw `customers`, `subscriptions`, and `invoices` CSV files into DuckDB (`bronze.*`).
   - Appends lineage metadata (`_batch_id`, `_ingested_at`, `_source_file`) and persists immutable Parquet snapshots.
2. **Data Quality & Quarantine Gate (`src/saas_pipeline/quality.py`)**
   - Validates primary key uniqueness, non null keys, positive billing amounts, and referential integrity against `bronze.customers`.
   - Routes failing records into `quarantine.invalid_invoices` with an explicit `rejection_reason` and outputs `reports/quality_report.json`.
3. **Silver Layer (`sql/silver/`)**
   - Deduplicates customers, subscriptions, and invoices via SQL window functions (`ROW_NUMBER`).
   - Normalizes segment, plan, region, and currency values into clean typed tables (`silver.*`).
4. **Gold Analytical Marts (`sql/gold/`)**
   - `gold.mart_monthly_mrr`: Monthly MRR waterfall (New, Expansion, Contraction, Churned, Net New MRR), ARR, Net Revenue Retention (NRR), and Logo Churn %.
   - `gold.mart_cohort_retention`: Monthly signup cohort logo retention and MRR retention curves.
   - `gold.mart_segment_economics`: Segment level ARPA, CAC, realized LTV, LTV/CAC ratio, and cumulative churn.
5. **Executive Delivery (`src/saas_pipeline/report.py`)**
   - Exports `reports/kpi_snapshot.json`, `reports/quality_report.json`, and `reports/executive_summary.md`.

## Verified Sample Output (`seed=42`, 480 B2B Accounts, 12 Months)

| Metric | Value |
| :--- | ---: |
| Latest Billing Month | `2025-12-01` |
| Ending MRR | `$201,030.00` |
| Ending ARR | `$2,412,360.00` |
| Active Accounts | `420` |
| Net Revenue Retention (NRR) | `100.23%` |
| Monthly Logo Churn | `2.13%` |
| Invoice Data Quality Pass Rate | `99.71%` (`2,739 / 2,747` valid, `8` quarantined) |

### Segment Economics

| Segment | Accounts | Active | Churn % | ARPA (USD) | LTV/CAC | Revenue (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mid-Market | 159 | 141 | 11.32% | $491.10 | 2.12x | $476,888.00 |
| SMB | 250 | 210 | 16.00% | $263.95 | 2.32x | $408,061.00 |
| Enterprise | 71 | 69 | 2.82% | $961.37 | 1.41x | $337,712.00 |

## Project Structure

```text
saas-revenue-medallion-pipeline/
├── docs/architecture.png         # Editorial Medallion architecture diagram
├── sql/
│   ├── silver/                   # Deduplication, schema typing & normalization SQL
│   └── gold/                     # MRR waterfall, cohort retention & unit economics marts
├── src/saas_pipeline/
│   ├── config.py                 # Typed path & execution settings
│   ├── generate_raw.py           # Deterministic raw B2B SaaS generator with injected anomalies
│   ├── bronze.py                 # Raw CSV ingestion + Parquet snapshot + lineage metadata
│   ├── quality.py                # Declarative validation & quarantine routing
│   ├── transforms.py             # Deterministic SQL layer runner
│   ├── report.py                 # JSON & Markdown executive report exporter
│   └── cli.py                    # CLI entry point (`saas-pipeline` / `python -m saas_pipeline`)
└── tests/
    └── test_pipeline.py          # Quarantine, MRR waterfall math & determinism assertions
```

## Quickstart

```bash
git clone https://github.com/pedrombz/saas-revenue-medallion-pipeline.git
cd saas-revenue-medallion-pipeline

python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# Run the complete Bronze -> Silver -> Gold pipeline
python -m saas_pipeline --customers 480 --seed 42

# Run linter and automated tests
ruff check src tests
pytest -v
```

## License

MIT License. See [LICENSE](./LICENSE) for details.

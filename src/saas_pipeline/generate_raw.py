"""Deterministic raw B2B SaaS dataset generator with realistic data anomalies."""

from __future__ import annotations

import random
from datetime import date
from pathlib import Path

import pandas as pd

PLANS: dict[str, dict[str, float]] = {
    "Starter": {"price": 99.0, "cac": 320.0},
    "Growth": {"price": 349.0, "cac": 1150.0},
    "Scale": {"price": 1299.0, "cac": 4200.0},
}

SEGMENTS = ["SMB", "Mid-Market", "Enterprise"]
REGIONS = ["NA", "EMEA", "LATAM", "APAC"]
PLAN_ORDER = ["Starter", "Growth", "Scale"]


def _month_start(year: int, month: int) -> date:
    return date(year, month, 1)


def _add_months(d: date, offset: int) -> date:
    total = (d.year * 12 + (d.month - 1)) + offset
    return date(total // 12, (total % 12) + 1, 1)


def generate_raw_datasets(
    output_dir: Path,
    seed: int = 42,
    num_customers: int = 480,
) -> dict[str, int]:
    """Generate raw customers, subscriptions, and monthly invoices CSVs.

    Intentionally injects a small, deterministic fraction of real-world anomalies
    (duplicate invoice IDs, whitespace/casing inconsistencies, negative invoice
    amounts, and orphan foreign keys) so downstream quality gates are exercised.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    start_year = 2025
    total_months = 12

    customers_rows: list[dict[str, object]] = []
    subscriptions_rows: list[dict[str, object]] = []
    invoices_rows: list[dict[str, object]] = []

    invoice_seq = 1
    sub_seq = 1

    for idx in range(1, num_customers + 1):
        cust_id = f"CUST-{idx:05d}"
        signup_month_offset = rng.randint(0, total_months - 1)
        signup_date = _add_months(_month_start(start_year, 1), signup_month_offset)

        segment = rng.choices(SEGMENTS, weights=[0.55, 0.30, 0.15], k=1)[0]
        region = rng.choices(REGIONS, weights=[0.42, 0.28, 0.18, 0.12], k=1)[0]

        if segment == "SMB":
            plan = rng.choices(PLAN_ORDER, weights=[0.70, 0.27, 0.03], k=1)[0]
            monthly_churn_prob = 0.048
        elif segment == "Mid-Market":
            plan = rng.choices(PLAN_ORDER, weights=[0.18, 0.62, 0.20], k=1)[0]
            monthly_churn_prob = 0.026
        else:
            plan = rng.choices(PLAN_ORDER, weights=[0.02, 0.28, 0.70], k=1)[0]
            monthly_churn_prob = 0.012

        # Occasional messy casing/whitespace in raw source
        raw_region = f" {region.lower()} " if idx % 29 == 0 else region
        raw_segment = segment.lower() if idx % 37 == 0 else segment

        customers_rows.append(
            {
                "customer_id": cust_id,
                "company_name": f"Account {idx:04d} Labs",
                "segment": raw_segment,
                "region": raw_region,
                "signup_date": signup_date.isoformat(),
                "acquisition_cost_usd": PLANS[plan]["cac"],
            }
        )

        current_plan = plan
        sub_id = f"SUB-{sub_seq:05d}"
        sub_seq += 1
        active = True
        cancelled_date: str | None = None

        for m_offset in range(signup_month_offset, total_months):
            billing_date = _add_months(_month_start(start_year, 1), m_offset)

            if m_offset > signup_month_offset:
                roll = rng.random()
                if roll < monthly_churn_prob:
                    active = False
                    cancelled_date = billing_date.isoformat()
                    break
                if roll < monthly_churn_prob + 0.035 and current_plan != "Scale":
                    current_plan = PLAN_ORDER[PLAN_ORDER.index(current_plan) + 1]
                elif roll < monthly_churn_prob + 0.050 and current_plan != "Starter":
                    current_plan = PLAN_ORDER[PLAN_ORDER.index(current_plan) - 1]

            amount = PLANS[current_plan]["price"]
            raw_currency = "usd " if invoice_seq % 41 == 0 else "USD"
            raw_plan = f" {current_plan.upper()}" if invoice_seq % 47 == 0 else current_plan

            invoices_rows.append(
                {
                    "invoice_id": f"INV-{invoice_seq:06d}",
                    "subscription_id": sub_id,
                    "customer_id": cust_id,
                    "billing_month": billing_date.isoformat(),
                    "plan_name": raw_plan,
                    "amount_usd": amount,
                    "currency": raw_currency,
                    "status": "paid",
                }
            )
            invoice_seq += 1

        subscriptions_rows.append(
            {
                "subscription_id": sub_id,
                "customer_id": cust_id,
                "initial_plan": plan,
                "current_plan": current_plan,
                "start_date": signup_date.isoformat(),
                "cancelled_date": cancelled_date,
                "status": "active" if active else "cancelled",
            }
        )

    # Inject controlled, deterministic raw anomalies for Data Quality testing
    # 1. Exact duplicate customer rows (3 rows)
    customers_rows.extend(customers_rows[:3])

    # 2. Duplicate invoice IDs (5 rows)
    invoices_rows.extend(invoices_rows[:5])

    # 3. Corrupted invoice records (negative amount, null customer_id, orphan customer)
    invoices_rows.extend(
        [
            {
                "invoice_id": "INV-999001",
                "subscription_id": "SUB-00001",
                "customer_id": "CUST-00001",
                "billing_month": "2025-06-01",
                "plan_name": "Growth",
                "amount_usd": -349.0,
                "currency": "USD",
                "status": "paid",
            },
            {
                "invoice_id": "INV-999002",
                "subscription_id": "SUB-00002",
                "customer_id": None,
                "billing_month": "2025-07-01",
                "plan_name": "Starter",
                "amount_usd": 99.0,
                "currency": "USD",
                "status": "paid",
            },
            {
                "invoice_id": "INV-999003",
                "subscription_id": "SUB-99999",
                "customer_id": "CUST-99999",
                "billing_month": "2025-08-01",
                "plan_name": "Scale",
                "amount_usd": 1299.0,
                "currency": "USD",
                "status": "paid",
            },
        ]
    )

    datasets = {
        "customers": pd.DataFrame(customers_rows),
        "subscriptions": pd.DataFrame(subscriptions_rows),
        "invoices": pd.DataFrame(invoices_rows),
    }

    counts: dict[str, int] = {}
    for name, df in datasets.items():
        path = output_dir / f"{name}.csv"
        df.to_csv(path, index=False)
        counts[name] = len(df)

    return counts

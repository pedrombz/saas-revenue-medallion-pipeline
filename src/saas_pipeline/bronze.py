"""Bronze layer ingestion: raw CSV landing into DuckDB with lineage metadata."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import duckdb

TABLES = ("customers", "subscriptions", "invoices")


def ingest_bronze(
    con: duckdb.DuckDBPyConnection,
    bronze_dir: Path,
    batch_id: str,
) -> dict[str, int]:
    """Load raw CSV files into bronze schema and persist Parquet snapshots."""
    con.execute("CREATE SCHEMA IF NOT EXISTS bronze;")
    ingested_at = datetime.now(UTC).isoformat()
    row_counts: dict[str, int] = {}

    for table in TABLES:
        csv_path = bronze_dir / f"{table}.csv"
        if not csv_path.exists():
            raise FileNotFoundError(f"Expected raw file not found: {csv_path}")

        parquet_path = bronze_dir / f"{table}.parquet"
        con.execute(
            f"""
            CREATE OR REPLACE TABLE bronze.{table} AS
            SELECT
                *,
                ? AS _batch_id,
                ? AS _ingested_at,
                ? AS _source_file
            FROM read_csv_auto(?, header = true, all_varchar = false);
            """,
            [batch_id, ingested_at, csv_path.name, str(csv_path)],
        )
        con.execute(
            f"COPY bronze.{table} TO '{parquet_path.as_posix()}' (FORMAT PARQUET);"
        )
        count = con.execute(f"SELECT COUNT(*) FROM bronze.{table};").fetchone()[0]
        row_counts[table] = int(count)

    return row_counts

"""Silver and Gold SQL transformation runners."""

from __future__ import annotations

from pathlib import Path

import duckdb


def run_sql_layer(con: duckdb.DuckDBPyConnection, layer_dir: Path) -> list[str]:
    """Execute all .sql files in a layer directory in deterministic alphabetical order."""
    if not layer_dir.exists():
        raise FileNotFoundError(f"SQL layer directory not found: {layer_dir}")

    executed: list[str] = []
    for sql_file in sorted(layer_dir.glob("*.sql")):
        query = sql_file.read_text(encoding="utf-8")
        con.execute(query)
        executed.append(sql_file.name)

    return executed

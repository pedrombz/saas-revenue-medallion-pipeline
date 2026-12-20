"""Configuration and filesystem paths for the Medallion pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PipelineConfig:
    """Typed path and execution configuration."""

    root_dir: Path
    data_dir: Path
    bronze_dir: Path
    reports_dir: Path
    sql_dir: Path
    warehouse_path: Path
    seed: int = 42

    @classmethod
    def default(cls, root_dir: Path | None = None, seed: int = 42) -> PipelineConfig:
        base = (root_dir or Path(__file__).resolve().parents[2]).resolve()
        data_dir = base / "data"
        return cls(
            root_dir=base,
            data_dir=data_dir,
            bronze_dir=data_dir / "bronze",
            reports_dir=base / "reports",
            sql_dir=base / "sql",
            warehouse_path=data_dir / "warehouse.duckdb",
            seed=seed,
        )

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.bronze_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

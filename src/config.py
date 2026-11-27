"""Central configuration and paths for HR Attendance & Payroll Anomaly Radar."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
BRONZE_DIR = DATA_DIR / "bronze"
SILVER_DIR = DATA_DIR / "silver"
GOLD_DIR = DATA_DIR / "gold"
SQL_DIR = ROOT_DIR / "sql"
DB_PATH = DATA_DIR / "hr_radar.duckdb"


def ensure_dirs() -> None:
    """Create local data directories if they do not exist."""
    for path in (BRONZE_DIR, SILVER_DIR, GOLD_DIR):
        path.mkdir(parents=True, exist_ok=True)

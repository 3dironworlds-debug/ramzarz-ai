from __future__ import annotations

from importlib import metadata

from .config import APP_VERSION, DB_PATH, REPORT_DIR
from .database import Database
from .model_manager import ChronosModelManager


def _version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "NOT INSTALLED"


def main():
    print("=" * 72)
    print(f"Ramzarz AI diagnostic - version {APP_VERSION}")
    print("=" * 72)

    print("python packages:")
    for pkg in (
        "torch",
        "chronos-forecasting",
        "transformers",
        "huggingface-hub",
        "xgboost",
        "PySide6",
        "ccxt",
        "pandas",
        "scikit-learn",
    ):
        print(f"  {pkg}: {_version(pkg)}")

    try:
        import torch
        print(f"CUDA available: {torch.cuda.is_available()}")
        if torch.cuda.is_available():
            print(f"GPU: {torch.cuda.get_device_name(0)}")
            print(f"CUDA runtime: {torch.version.cuda}")
    except Exception as exc:
        print(f"Torch diagnostic error: {exc}")

    try:
        import xgboost as xgb
        print(f"XGBoost import: OK ({xgb.__version__})")
    except Exception as exc:
        print(f"XGBoost import: ERROR ({exc})")

    manager = ChronosModelManager()
    status = manager.status()
    print(f"Chronos installed: {status.installed}")
    print(f"Chronos ready in memory: {status.ready}")
    print(f"Chronos path: {status.local_path}")
    print(f"Chronos size MB: {status.size_mb:.1f}")

    try:
        db = Database(DB_PATH)
        with db.connect() as con:
            columns = {
                row[1]
                for row in con.execute(
                    "PRAGMA table_info(predictions)"
                ).fetchall()
            }
        required = {
            "chronos_weight",
            "xgboost_weight",
            "xgboost_predicted_price",
            "horizon_step",
            "horizon_unit",
            "report_id",
            "analysis_ts",
            "model_source_ts",
            "model_grid_position",
            "target_offset_seconds",
            "chronos_backtest_samples",
            "evaluation_method",
        }
        print(f"Database: OK ({DB_PATH})")
        print(
            f"Forecast schema: {'OK' if required.issubset(columns) else 'INCOMPLETE'}"
        )
    except Exception as exc:
        print(f"Database diagnostic error: {exc}")

    print("Time alignment contract: H01=+3600s, D01=+86400s from analysis_ts")
    print("Evaluation contract: 1m_interpolated")
    print(f"Report directory: {REPORT_DIR}")
    print("=" * 72)


if __name__ == "__main__":
    main()

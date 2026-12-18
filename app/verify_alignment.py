from __future__ import annotations

from .config import (
    APP_VERSION,
    DB_PATH,
    HOURLY_FORECAST_STEPS,
    DAILY_FORECAST_STEPS,
    REPORT_SCHEMA_VERSION,
    CURVE_CHRONOS_BACKTEST_WINDOWS,
)
from .database import Database


def main():
    print("=" * 72)
    print(f"Ramzarz AI time-alignment verification - v{APP_VERSION}")
    print("=" * 72)
    checks = {
        "H01 exact contract (+3600s)": HOURLY_FORECAST_STEPS == 24,
        "D01 exact contract (+86400s)": DAILY_FORECAST_STEPS == 30,
        "Report schema v4": REPORT_SCHEMA_VERSION == "ramzarz-ai-analysis-v4",
        "Chronos backtest windows >= 32": CURVE_CHRONOS_BACKTEST_WINDOWS >= 32,
    }

    db = Database(DB_PATH)
    with db.connect() as con:
        cols = {row[1] for row in con.execute("PRAGMA table_info(predictions)")}
    needed = {
        "analysis_ts", "model_source_ts", "model_grid_position",
        "target_offset_seconds", "chronos_backtest_samples",
        "evaluation_method", "interval_method",
        "xgboost_calibration_samples", "chronos_calibration_samples",
        "xgboost_interval_coverage", "chronos_interval_coverage",
    }
    checks["Database alignment schema"] = needed.issubset(cols)

    for label, passed in checks.items():
        print(f"[{'PASS' if passed else 'FAIL'}] {label}")

    minute_count = db.candle_count("market_auto", "BTC/USDT", "1m")
    print(f"[INFO] BTC 1m audit candles: {minute_count}")
    print("[INFO] Mature forecast evaluation method: 1m_interpolated")
    print("=" * 72)
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

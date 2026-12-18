from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable

import pandas as pd


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;

CREATE TABLE IF NOT EXISTS candles (
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    ts INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    PRIMARY KEY (exchange, symbol, timeframe, ts)
);

CREATE INDEX IF NOT EXISTS idx_candles_lookup
ON candles(exchange, symbol, timeframe, ts);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_ts INTEGER NOT NULL,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    horizon TEXT NOT NULL,
    source_timeframe TEXT NOT NULL,
    source_ts INTEGER NOT NULL,
    source_price REAL NOT NULL,
    predicted_return REAL NOT NULL,
    predicted_price REAL NOT NULL,
    lower_price REAL NOT NULL,
    upper_price REAL NOT NULL,
    direction_prob REAL NOT NULL,
    confidence REAL NOT NULL,
    validation_mae REAL,
    validation_direction_accuracy REAL,
    target_ts INTEGER NOT NULL,
    actual_price REAL,
    actual_return REAL,
    direction_correct INTEGER,
    evaluated_ts INTEGER,
    model_name TEXT DEFAULT 'baseline',
    baseline_predicted_price REAL,
    chronos_predicted_price REAL,
    chronos_weight REAL,
    ai_device TEXT,
    model_version TEXT,
    baseline_validation_mae REAL,
    chronos_validation_mae REAL,
    baseline_direction_accuracy REAL,
    chronos_direction_accuracy REAL,
    xgboost_predicted_price REAL,
    xgboost_weight REAL,
    xgboost_validation_mae REAL,
    xgboost_direction_accuracy REAL,
    horizon_step INTEGER,
    horizon_unit TEXT,
    report_id TEXT,
    analysis_ts INTEGER,
    model_source_ts INTEGER,
    model_grid_position REAL,
    target_offset_seconds REAL,
    xgboost_validation_samples INTEGER,
    chronos_backtest_samples INTEGER,
    evaluation_method TEXT,
    interval_method TEXT,
    xgboost_calibration_samples INTEGER,
    chronos_calibration_samples INTEGER,
    xgboost_interval_coverage REAL,
    chronos_interval_coverage REAL
);

CREATE INDEX IF NOT EXISTS idx_predictions_symbol
ON predictions(exchange, symbol, horizon, created_ts);

CREATE TABLE IF NOT EXISTS sync_state (
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    last_ts INTEGER,
    updated_ts INTEGER NOT NULL,
    PRIMARY KEY(exchange, symbol, timeframe)
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=30)
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def initialize(self):
        with self.connect() as con:
            con.executescript(SCHEMA)
            self._migrate_legacy_exchange_key(con)
            self._ensure_prediction_columns(con)
            self._mark_legacy_alignment_predictions(con)

    def _migrate_legacy_exchange_key(self, con):
        """
        نسخه‌های 0.1.0 تا 0.1.2 داده را با exchange='binance' ذخیره می‌کردند.
        از 0.1.3 دیتاست منطقی market_auto است تا منبع واقعی بتواند خودکار عوض شود.
        این مهاجرت داده قبلی را بدون حذف سابقه به کلید جدید منتقل می‌کند.
        """
        target = "market_auto"
        legacy = "binance"

        con.execute(
            """
            INSERT OR IGNORE INTO candles(
                exchange, symbol, timeframe, ts, open, high, low, close, volume
            )
            SELECT ?, symbol, timeframe, ts, open, high, low, close, volume
            FROM candles
            WHERE exchange=?
            """,
            (target, legacy),
        )
        con.execute("DELETE FROM candles WHERE exchange=?", (legacy,))

        con.execute(
            "UPDATE predictions SET exchange=? WHERE exchange=?",
            (target, legacy),
        )

        con.execute(
            """
            INSERT OR REPLACE INTO sync_state(
                exchange, symbol, timeframe, last_ts, updated_ts
            )
            SELECT ?, symbol, timeframe, last_ts, updated_ts
            FROM sync_state
            WHERE exchange=?
            """,
            (target, legacy),
        )
        con.execute("DELETE FROM sync_state WHERE exchange=?", (legacy,))

    def _ensure_prediction_columns(self, con):
        """مهاجرت بدون حذف دیتای نسخه‌های قدیمی برای متادیتای Ensemble."""
        existing = {row[1] for row in con.execute("PRAGMA table_info(predictions)").fetchall()}
        additions = {
            "model_name": "TEXT DEFAULT 'baseline'",
            "baseline_predicted_price": "REAL",
            "chronos_predicted_price": "REAL",
            "chronos_weight": "REAL",
            "ai_device": "TEXT",
            "model_version": "TEXT",
            "baseline_validation_mae": "REAL",
            "chronos_validation_mae": "REAL",
            "baseline_direction_accuracy": "REAL",
            "chronos_direction_accuracy": "REAL",
            "xgboost_predicted_price": "REAL",
            "xgboost_weight": "REAL",
            "xgboost_validation_mae": "REAL",
            "xgboost_direction_accuracy": "REAL",
            "horizon_step": "INTEGER",
            "horizon_unit": "TEXT",
            "report_id": "TEXT",
            "analysis_ts": "INTEGER",
            "model_source_ts": "INTEGER",
            "model_grid_position": "REAL",
            "target_offset_seconds": "REAL",
            "xgboost_validation_samples": "INTEGER",
            "chronos_backtest_samples": "INTEGER",
            "evaluation_method": "TEXT",
            "interval_method": "TEXT",
            "xgboost_calibration_samples": "INTEGER",
            "chronos_calibration_samples": "INTEGER",
            "xgboost_interval_coverage": "REAL",
            "chronos_interval_coverage": "REAL",
        }
        for name, sql_type in additions.items():
            if name not in existing:
                con.execute(f"ALTER TABLE predictions ADD COLUMN {name} {sql_type}")

    def _mark_legacy_alignment_predictions(self, con):
        """نسخه‌های قبل از 0.3.1 افق را به timestamp شروع کندل متصل می‌کردند.
        رکوردها حفظ می‌شوند، اما از Ground Truth جدید جدا می‌مانند.
        """
        con.execute(
            """
            UPDATE predictions
            SET evaluation_method='legacy_alignment_invalid'
            WHERE analysis_ts IS NULL
              AND (evaluation_method IS NULL OR evaluation_method='')
            """
        )

    def upsert_candles(self, rows: Iterable[tuple]):
        sql = """
        INSERT INTO candles(exchange, symbol, timeframe, ts, open, high, low, close, volume)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(exchange, symbol, timeframe, ts) DO UPDATE SET
            open=excluded.open,
            high=excluded.high,
            low=excluded.low,
            close=excluded.close,
            volume=excluded.volume
        """
        with self.connect() as con:
            con.executemany(sql, rows)

    def latest_ts(self, exchange: str, symbol: str, timeframe: str):
        with self.connect() as con:
            row = con.execute(
                """SELECT MAX(ts) FROM candles
                   WHERE exchange=? AND symbol=? AND timeframe=?""",
                (exchange, symbol, timeframe),
            ).fetchone()
        return row[0] if row and row[0] is not None else None

    def earliest_ts(self, exchange: str, symbol: str, timeframe: str):
        with self.connect() as con:
            row = con.execute(
                """SELECT MIN(ts) FROM candles
                   WHERE exchange=? AND symbol=? AND timeframe=?""",
                (exchange, symbol, timeframe),
            ).fetchone()
        return row[0] if row and row[0] is not None else None

    def candle_count(self, exchange: str, symbol: str, timeframe: str) -> int:
        with self.connect() as con:
            row = con.execute(
                """SELECT COUNT(*) FROM candles
                   WHERE exchange=? AND symbol=? AND timeframe=?""",
                (exchange, symbol, timeframe),
            ).fetchone()
        return int(row[0])

    def load_candles(self, exchange: str, symbol: str, timeframe: str, limit: int | None = None):
        sql = """
        SELECT ts, open, high, low, close, volume
        FROM candles
        WHERE exchange=? AND symbol=? AND timeframe=?
        ORDER BY ts ASC
        """
        params = [exchange, symbol, timeframe]
        if limit:
            sql = """
            SELECT * FROM (
                SELECT ts, open, high, low, close, volume
                FROM candles
                WHERE exchange=? AND symbol=? AND timeframe=?
                ORDER BY ts DESC LIMIT ?
            ) ORDER BY ts ASC
            """
            params.append(limit)

        with self.connect() as con:
            df = pd.read_sql_query(sql, con, params=params)

        if not df.empty:
            df["datetime"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
        return df

    def save_prediction(self, p: dict):
        columns = [
            "created_ts", "exchange", "symbol", "horizon", "source_timeframe",
            "source_ts", "source_price", "predicted_return", "predicted_price",
            "lower_price", "upper_price", "direction_prob", "confidence",
            "validation_mae", "validation_direction_accuracy", "target_ts",
            "model_name", "baseline_predicted_price", "chronos_predicted_price",
            "chronos_weight", "ai_device", "model_version",
            "baseline_validation_mae", "chronos_validation_mae",
            "baseline_direction_accuracy", "chronos_direction_accuracy",
            "xgboost_predicted_price", "xgboost_weight",
            "xgboost_validation_mae", "xgboost_direction_accuracy",
            "horizon_step", "horizon_unit", "report_id",
            "analysis_ts", "model_source_ts", "model_grid_position",
            "target_offset_seconds", "xgboost_validation_samples",
            "chronos_backtest_samples", "evaluation_method",
            "interval_method", "xgboost_calibration_samples",
            "chronos_calibration_samples", "xgboost_interval_coverage",
            "chronos_interval_coverage",
        ]
        marks = ",".join("?" for _ in columns)
        with self.connect() as con:
            cur = con.execute(
                f"INSERT INTO predictions({','.join(columns)}) VALUES ({marks})",
                [p.get(c) for c in columns],
            )
            return cur.lastrowid

    def recent_predictions(self, symbol: str, limit: int = 100):
        with self.connect() as con:
            return pd.read_sql_query(
                """
                SELECT * FROM predictions
                WHERE symbol=?
                ORDER BY created_ts DESC
                LIMIT ?
                """,
                con, params=[symbol, limit]
            )


    def evaluate_pending_predictions(self, exchange: str, symbol: str, now_ms: int):
        """
        ارزیابی Forecast با دیتای ۱ دقیقه‌ای و زمان هدف واقعی.

        قیمت واقعی از کندل ۱ دقیقه‌ای حاوی target_ts تخمین زده می‌شود؛
        بین Open و Close همان دقیقه به نسبت زمان داخل دقیقه Interpolate می‌کنیم.
        اگر دیتای ۱ دقیقه‌ای نزدیک target موجود نباشد، Forecast را ارزیابی نمی‌کنیم
        تا نتیجه اشتباه به عنوان Ground Truth وارد دیتابیس نشود.
        """
        from .config import EVALUATION_MAX_MINUTE_GAP_MS

        with self.connect() as con:
            pending = con.execute(
                """
                SELECT id, source_price, target_ts
                FROM predictions
                WHERE exchange=? AND symbol=?
                  AND actual_price IS NULL
                  AND target_ts<=?
                  AND analysis_ts IS NOT NULL
                  AND COALESCE(evaluation_method, '') != 'legacy_alignment_invalid'
                ORDER BY target_ts ASC
                """,
                (exchange, symbol, now_ms),
            ).fetchall()

            for pid, source_price, target_ts in pending:
                minute = con.execute(
                    """
                    SELECT ts, open, close
                    FROM candles
                    WHERE exchange=? AND symbol=? AND timeframe='1m' AND ts<=?
                    ORDER BY ts DESC
                    LIMIT 1
                    """,
                    (exchange, symbol, int(target_ts)),
                ).fetchone()

                if not minute:
                    continue

                candle_ts, candle_open, candle_close = minute
                gap = int(target_ts) - int(candle_ts)
                if gap < 0 or gap >= min(60_000, EVALUATION_MAX_MINUTE_GAP_MS) or candle_ts + 60_000 > now_ms:
                    continue

                fraction = min(1.0, max(0.0, gap / 60_000.0))
                actual_price = float(candle_open) + (
                    float(candle_close) - float(candle_open)
                ) * fraction
                actual_return = (actual_price / float(source_price)) - 1.0

                pred = con.execute(
                    "SELECT predicted_return FROM predictions WHERE id=?",
                    (pid,),
                ).fetchone()
                if not pred:
                    continue

                predicted_return = float(pred[0])
                correct = int((predicted_return >= 0) == (actual_return >= 0))
                con.execute(
                    """
                    UPDATE predictions
                    SET actual_price=?, actual_return=?, direction_correct=?,
                        evaluated_ts=?, evaluation_method='1m_interpolated'
                    WHERE id=?
                    """,
                    (actual_price, actual_return, correct, now_ms, pid),
                )


    def prediction_rows_for_report(self, symbol: str, limit: int = 300):
        """آخرین پیش‌بینی‌ها همراه با نتیجه واقعی برای گزارش قابل بررسی."""
        with self.connect() as con:
            return pd.read_sql_query(
                """
                SELECT *
                FROM predictions
                WHERE symbol=?
                ORDER BY created_ts DESC, target_ts ASC
                LIMIT ?
                """,
                con,
                params=[symbol, limit],
            )

    def stats(self, exchange: str, symbol: str):
        result = {}
        with self.connect() as con:
            for tf in ("1m", "1h", "1d", "1M"):
                row = con.execute(
                    "SELECT COUNT(*), MIN(ts), MAX(ts) FROM candles WHERE exchange=? AND symbol=? AND timeframe=?",
                    (exchange, symbol, tf),
                ).fetchone()
                result[tf] = {"count": row[0], "min": row[1], "max": row[2]}
        return result

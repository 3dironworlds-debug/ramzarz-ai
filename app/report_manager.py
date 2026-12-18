from __future__ import annotations

from .i18n import tr, language

import json
import math
import shutil
from dataclasses import asdict
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .config import (
    APP_NAME,
    APP_VERSION,
    CHRONOS_MODEL_REPO,
    CHRONOS_MODEL_REVISION,
    EXCHANGE_ID,
    REPORT_DIR,
    REPORT_RECENT_DAILY_CANDLES,
    REPORT_RECENT_EVALUATIONS,
    REPORT_RECENT_HOURLY_CANDLES,
    REPORT_SCHEMA_VERSION,
)
from .database import Database
from .indicators import latest_indicator_snapshot
from .logging_fa import get_logger
from .predictor import ForecastBundle


def _finite_or_none(value):
    if value is None:
        return None
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except Exception:
        return value


def _rows(df: pd.DataFrame) -> list[dict]:
    result = []
    if df is None or df.empty:
        return result
    for row in df.to_dict(orient="records"):
        clean = {}
        for key, value in row.items():
            if isinstance(value, pd.Timestamp):
                clean[key] = value.isoformat()
            elif isinstance(value, (np.integer,)):
                clean[key] = int(value)
            elif isinstance(value, (np.floating, float)):
                clean[key] = _finite_or_none(value)
            elif pd.isna(value):
                clean[key] = None
            else:
                clean[key] = value
        result.append(clean)
    return result


class AnalysisReportManager:
    def __init__(self, db: Database):
        self.db = db
        self.root = Path(REPORT_DIR)
        self.root.mkdir(parents=True, exist_ok=True)
        self.logger = get_logger()

    def _model_versions(self) -> dict[str, str]:
        packages = {}
        for pkg in (
            "xgboost",
            "chronos-forecasting",
            "torch",
            "transformers",
            "pandas",
            "numpy",
            "scikit-learn",
        ):
            try:
                packages[pkg] = metadata.version(pkg)
            except Exception:
                packages[pkg] = "unknown"
        return packages

    @staticmethod
    def _forecast_item(item) -> dict:
        d = item.as_dict()
        unit = item.horizon_unit
        d["horizon_label_en"] = f"{item.step} {unit}" + ("s" if item.step != 1 else "")
        return {k: _finite_or_none(v) for k, v in d.items()}

    def _market_context(self, symbol: str) -> dict:
        hourly = self.db.load_candles(
            EXCHANGE_ID, symbol, "1h", limit=REPORT_RECENT_HOURLY_CANDLES
        )
        daily = self.db.load_candles(
            EXCHANGE_ID, symbol, "1d", limit=REPORT_RECENT_DAILY_CANDLES
        )

        indicators = latest_indicator_snapshot(hourly) if not hourly.empty else {}
        indicators = {k: _finite_or_none(v) for k, v in indicators.items()}

        minute = self.db.load_candles(
            EXCHANGE_ID, symbol, "1m", limit=180
        )

        return {
            "indicators_latest_hourly": indicators,
            "recent_minute_candles": _rows(
                minute[["ts", "open", "high", "low", "close", "volume"]]
                if not minute.empty else minute
            ),
            "recent_hourly_candles": _rows(
                hourly[["ts", "open", "high", "low", "close", "volume"]]
                if not hourly.empty else hourly
            ),
            "recent_daily_candles": _rows(
                daily[["ts", "open", "high", "low", "close", "volume"]]
                if not daily.empty else daily
            ),
        }

    def _evaluation_history(self, symbol: str) -> list[dict]:
        df = self.db.prediction_rows_for_report(
            symbol,
            limit=REPORT_RECENT_EVALUATIONS,
        )
        return _rows(df)

    def build_payload(
        self,
        symbol: str,
        provider_name: str,
        bundle: ForecastBundle | None = None,
    ) -> dict:
        now = datetime.now(timezone.utc)
        payload: dict[str, Any] = {
            "schema_version": REPORT_SCHEMA_VERSION,
            "report_type": (
                "full_forecast_and_audit"
                if bundle is not None
                else "audit_snapshot"
            ),
            "app": {
                "name": APP_NAME,
                "name_en": "Ramzarz AI — Market Forecasting Lab",
                "interface_language": language(),
                "version": APP_VERSION,
            },
            "generated_at_utc": now.isoformat(),
            "symbol": symbol,
            "market_data": {
                "logical_dataset": EXCHANGE_ID,
                "active_provider": provider_name,
            },
            "models": {
                "ensemble": "XGBoost direct multi-horizon + Chronos-2",
                "chronos_repo": CHRONOS_MODEL_REPO,
                "chronos_revision": CHRONOS_MODEL_REVISION,
                "package_versions": self._model_versions(),
            },
            "methodology": {
                "hourly_horizons": "H01..H24 anchored to analysis_ts; H01 = exactly +3600 seconds",
                "daily_horizons": "D01..D30 anchored to analysis_ts; D01 = exactly +86400 seconds",
                "xgboost": (
                    "One direct regression model per horizon using only historical "
                    "technical features. Time-ordered validation with overlapping training targets purged."
                ),
                "chronos": (
                    "One multi-step probabilistic forecast per timeframe, with "
                    "historical covariates and P10/P50/P90."
                ),
                "time_alignment": (
                    "Models forecast on candle grids. User horizons are anchored to the exact analysis time; "
                    "predictions are interpolated between adjacent direct grid horizons when analysis occurs mid-candle."
                ),
                "ensemble": (
                    "Per-horizon dynamic weighting from out-of-sample MAE and direction accuracy. "
                    "Chronos direction accuracy uses a Bayesian prior and sample-count reliability; "
                    "low-sample Chronos weights are capped conservatively."
                ),
                "evaluation": (
                    "Mature forecasts are evaluated against 1-minute OHLCV at target_ts using within-minute interpolation."
                ),
                "confidence_note": (
                    "Confidence is a calibrated heuristic score with explicit penalties "
                    "for model disagreement, low backtest evidence and poor interval coverage."
                ),
                "interval_calibration": (
                    "P10/P90 are calibrated from signed out-of-sample residuals per horizon. "
                    "XGBoost uses a held-out validation calibration/coverage split. Chronos uses "
                    "distributed walk-forward residuals with a volatility prior. Ensemble intervals "
                    "include an MAE floor and model-disagreement padding."
                ),
                "closed_candle_policy": (
                    "Only fully closed candles are used for model fitting and inference features. "
                    "In-progress OHLCV rows are excluded."
                ),
                "snapshot": (
                    "For forecast reports, market_context is frozen at analysis_ts and "
                    "is not re-queried at export time."
                ),
            },
            "review_instructions_en": "Review this research report independently; identify model disagreement, weak calibration evidence, high historical error and unsupported forecasts. Do not assume profitability.",
            "review_instructions_fa": (
                "این فایل برای بررسی مستقل طراحی شده است. هنگام ارسال به ChatGPT "
                "بگویید: «این گزارش Ramzarz AI را بررسی کن؛ افق‌هایی را که مدل‌ها "
                "با هم اختلاف زیاد دارند، وزن‌دهی مشکوک است، خطای تاریخی بالا است "
                "یا پیش‌بینی از ساختار بازار پشتیبانی نمی‌شود مشخص کن.»"
            ),
            "market_context": (
                bundle.market_context_snapshot
                if bundle is not None and bundle.market_context_snapshot is not None
                else self._market_context(symbol)
            ),
            "recent_prediction_evaluation": self._evaluation_history(symbol),
        }

        if bundle is not None:
            payload["forecast_run"] = {
                "report_id": bundle.report_id,
                "created_ts": bundle.created_ts,
                "current_price": _finite_or_none(bundle.current_price),
                "model_name": bundle.model_name,
                "xgboost_device": bundle.xgboost_device,
                "chronos_device": bundle.chronos_device,
                "warnings": bundle.warnings,
                "hourly": [
                    self._forecast_item(x) for x in bundle.hourly
                ],
                "daily": [
                    self._forecast_item(x) for x in bundle.daily
                ],
            }

        return payload

    def save(
        self,
        symbol: str,
        provider_name: str,
        bundle: ForecastBundle | None = None,
    ) -> Path:
        payload = self.build_payload(symbol, provider_name, bundle)
        now = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        ticker = symbol.split("/")[0].replace(":", "_")
        suffix = "FORECAST" if bundle is not None else "AUDIT"
        path = self.root / f"{ticker}_{suffix}_{now}.json"

        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        latest = self.root / f"{ticker}_LATEST.json"
        shutil.copy2(path, latest)

        self.logger.info(
            tr("گزارش تحلیل ذخیره شد | symbol=%s | path=%s"),
            symbol,
            path,
        )
        return path

from __future__ import annotations

from .i18n import tr, language, format_number

import math
import time
import uuid
from dataclasses import asdict, dataclass
from importlib import metadata
from typing import Callable

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error

from .config import (
    AUDIT_MINUTE_TIMEFRAME,
    CHRONOS_CONTEXT_LENGTH,
    CHRONOS_DIRECTION_PRIOR,
    CHRONOS_QUANTILES,
    CHRONOS_RELIABILITY_PRIOR,
    CHRONOS_WEIGHT_MAX_LOW_SAMPLE,
    CHRONOS_WEIGHT_MAX_MATURE,
    CHRONOS_WEIGHT_MAX_TINY_SAMPLE,
    CHRONOS_WEIGHT_MAX_DEVELOPING,
    CHRONOS_MATURE_SAMPLES,
    CHRONOS_WEIGHT_MIN,
    CURVE_CHRONOS_BACKTEST_WINDOWS,
    DAILY_FORECAST_STEPS,
    EXCHANGE_ID,
    HOURLY_FORECAST_STEPS,
    XGB_DAILY_LIMIT,
    XGB_HOURLY_LIMIT,
    XGB_MIN_ROWS,
    XGB_PARAMS,
    REPORT_RECENT_HOURLY_CANDLES,
    REPORT_RECENT_DAILY_CANDLES,
    CALIBRATION_Q_LOW,
    CALIBRATION_Q_HIGH,
    CALIBRATION_XGB_SPLIT,
    CALIBRATION_CHRONOS_SPLIT,
    CALIBRATION_PRIOR_STRENGTH,
    CALIBRATION_MAE_HALF_WIDTH_MULT,
    CALIBRATION_DISAGREEMENT_PADDING,
    CALIBRATION_MIN_COVERAGE,
)
from .database import Database
from .indicators import FEATURE_COLUMNS, add_features, latest_indicator_snapshot
from .logging_fa import get_logger
from .model_manager import ChronosModelManager


@dataclass
class EnginePoint:
    step: float
    predicted_return: float
    predicted_price: float
    lower_price: float
    upper_price: float
    up_probability: float
    validation_mae: float
    direction_accuracy: float
    validation_samples: int = 0
    residual_q10: float = float("nan")
    residual_q90: float = float("nan")
    interval_coverage: float = float("nan")
    calibration_samples: int = 0


@dataclass
class ChronosMetric:
    mae: float
    direction_accuracy: float
    samples: int
    residual_q10: float = float("nan")
    residual_q90: float = float("nan")
    interval_coverage: float = float("nan")
    calibration_samples: int = 0


@dataclass
class HorizonForecast:
    horizon_key: str
    horizon_label_fa: str
    horizon_unit: str
    step: int
    source_timeframe: str
    source_ts: int
    target_ts: int
    current_price: float

    analysis_ts: int
    model_source_ts: int
    model_grid_position: float
    target_offset_seconds: float

    xgboost_price: float
    chronos_price: float | None
    predicted_price: float
    predicted_return: float

    lower_price: float
    upper_price: float
    up_probability: float
    confidence: float

    xgboost_weight: float
    chronos_weight: float

    xgboost_mae: float
    chronos_mae: float | None
    xgboost_direction_accuracy: float
    chronos_direction_accuracy: float | None
    xgboost_validation_samples: int
    chronos_backtest_samples: int
    xgboost_calibration_samples: int
    chronos_calibration_samples: int
    xgboost_interval_coverage: float | None
    chronos_interval_coverage: float | None
    interval_method: str

    model_name: str
    xgboost_device: str
    chronos_device: str

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class ForecastBundle:
    report_id: str
    created_ts: int
    symbol: str
    current_price: float
    hourly: list[HorizonForecast]
    daily: list[HorizonForecast]
    xgboost_device: str
    chronos_device: str
    model_name: str
    warnings: list[str]
    market_context_snapshot: dict | None = None

    def as_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "created_ts": self.created_ts,
            "symbol": self.symbol,
            "current_price": self.current_price,
            "hourly": [x.as_dict() for x in self.hourly],
            "daily": [x.as_dict() for x in self.daily],
            "xgboost_device": self.xgboost_device,
            "chronos_device": self.chronos_device,
            "model_name": self.model_name,
            "warnings": list(self.warnings),
            "market_context_snapshot": self.market_context_snapshot,
        }


class Predictor:
    """
    موتور دو مدلی با هم‌ترازی زمانی واقعی.

    مدل‌ها روی Grid کندلی آموزش می‌بینند، اما خروجی کاربر از زمان واقعی اجرای تحلیل
    تعریف می‌شود. اگر زمان اجرا وسط کندل باشد، مقدار H01 / D01 با Interpolation
    بین افق‌های مستقیم اطراف زمان هدف ساخته می‌شود؛ بنابراین H01 همیشه دقیقاً
    60 دقیقه پس از analysis_ts و D01 همیشه 24 ساعت پس از analysis_ts است.
    """

    def __init__(self, db: Database, model_manager: ChronosModelManager | None = None,
                 exchange_id: str = EXCHANGE_ID):
        self.db = db
        self.exchange_id = exchange_id
        self.model_manager = model_manager or ChronosModelManager()
        self.logger = get_logger()
        self._chronos_curve_cache: dict[tuple, dict[int, ChronosMetric]] = {}
        self._xgb_device = self._detect_xgb_device()

    @staticmethod
    def _emit(progress: Callable[[str], None] | None, text: str):
        if progress:
            progress(text)

    @staticmethod
    def _normal_cdf(z: float) -> float:
        return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))

    @staticmethod
    def _period_ms(timeframe: str) -> int:
        return 60 * 60 * 1000 if timeframe == "1h" else 24 * 60 * 60 * 1000

    @staticmethod
    def _detect_xgb_device() -> str:
        try:
            import torch
            return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def _make_xgb(self, device: str):
        try:
            from xgboost import XGBRegressor
        except ImportError as exc:
            raise RuntimeError(
                tr('XGBoost نصب نیست. پس از نصب نسخه جدید، START.bat را یک\u200cبار اجرا کنید.')
            ) from exc
        params = dict(XGB_PARAMS)
        params["device"] = device
        return XGBRegressor(**params)

    @staticmethod
    def _regularize(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
        d = df[["ts", "datetime", "open", "high", "low", "close", "volume"]].copy()
        d = d.sort_values("datetime").drop_duplicates("datetime", keep="last")
        d = d.set_index("datetime")
        freq = "h" if timeframe == "1h" else "D"
        full_idx = pd.date_range(d.index.min(), d.index.max(), freq=freq, tz="UTC")
        d = d.reindex(full_idx)
        d["close"] = d["close"].ffill().bfill()
        for col in ("open", "high", "low"):
            d[col] = d[col].fillna(d["close"])
        d["volume"] = d["volume"].fillna(0.0)
        d["ts"] = (d.index.astype("int64") // 1_000_000).astype("int64")
        d["datetime"] = d.index
        return d.reset_index(drop=True)

    def _chronos_frame(self, df: pd.DataFrame, symbol: str, timeframe: str) -> pd.DataFrame:
        d = self._regularize(df, timeframe)
        feat = add_features(d)
        out = pd.DataFrame({
            "item_id": symbol,
            "timestamp": feat["datetime"].dt.tz_convert(None),
            "close": feat["close"].astype(float),
            "ret_1": feat["ret_1"],
            "ret_3": feat["ret_3"],
            "ret_7": feat["ret_7"],
            "ema9_ratio": feat["ema9_ratio"],
            "ema21_ratio": feat["ema21_ratio"],
            "ema50_ratio": feat["ema50_ratio"],
            "ema200_ratio": feat["ema200_ratio"],
            "rsi_scaled": feat["rsi_14"] / 100.0,
            "macd_ratio": feat["macd_ratio"],
            "bb_position": feat["bb_position"],
            "bb_width": feat["bb_width"],
            "atr_ratio": feat["atr_ratio"],
            "volume_ratio": feat["volume_ratio"],
            "roc_10": feat["roc_10"],
            "volatility_20": feat["volatility_20"],
            "range_ratio": feat["range_ratio"],
            "body_ratio": feat["body_ratio"],
        })
        out = out.replace([np.inf, -np.inf], np.nan).dropna().copy()
        covars = [c for c in out.columns if c not in {"item_id", "timestamp", "close"}]
        for col in covars:
            lo, hi = out[col].quantile([0.005, 0.995])
            out[col] = out[col].clip(lo, hi)
        return out.tail(CHRONOS_CONTEXT_LENGTH).reset_index(drop=True)

    def _clip_return(self, df: pd.DataFrame, step: int, predicted_return: float) -> float:
        step = max(1, int(round(step)))
        hist = (df["close"].shift(-step) / df["close"] - 1.0).dropna()
        if len(hist) < 100:
            return float(predicted_return)
        hist = hist.tail(min(1800, len(hist)))
        lo, hi = hist.quantile([0.0025, 0.9975])
        return float(np.clip(predicted_return, lo, hi))

    def _reference_price(self, symbol: str, fallback: float, analysis_ts: int) -> float:
        minute = self.db.load_candles(self.exchange_id, symbol, AUDIT_MINUTE_TIMEFRAME, limit=3)
        if minute.empty:
            return fallback
        last = minute.iloc[-1]
        # اگر دیتای دقیقه‌ای بیش از 10 دقیقه قدیمی است، روی آن تکیه نمی‌کنیم.
        if analysis_ts - int(last["ts"]) > 10 * 60_000:
            return fallback
        return float(last["close"])

    @staticmethod
    def _purged_split(rows, split):
        """Exclude training targets at or beyond the first validation feature time."""
        valid = rows.iloc[split:]
        train = rows.iloc[:split]
        if valid.empty:
            raise ValueError('Empty validation partition')
        train = train[train['target_ts'] < valid.iloc[0]['ts']]
        return train, valid

    def _xgb_curve(self, df: pd.DataFrame, max_steps: int, timeframe: str,
                   progress: Callable[[str], None] | None = None) -> dict[int, EnginePoint]:
        feat = add_features(df).replace([np.inf, -np.inf], np.nan)
        usable = feat.dropna(subset=FEATURE_COLUMNS).copy()
        if len(usable) < XGB_MIN_ROWS:
            raise RuntimeError((tr('داده کافی برای XGBoost وجود ندارد. حداقل ') + f'{XGB_MIN_ROWS}' + tr(' ردیف لازم است.')))

        latest_x = usable.loc[[usable.index[-1]], FEATURE_COLUMNS].astype(float)
        current = float(usable.iloc[-1]["close"])
        results: dict[int, EnginePoint] = {}
        device = self._xgb_device
        self._emit(progress, (tr('XGBoost روی ') + f'{device.upper()}' + tr(' • ساخت ') + f'{max_steps}' + tr(' افق مستقیم...')))

        for step in range(1, max_steps + 1):
            work = feat.copy()
            work["target_return"] = work["close"].shift(-step) / work["close"] - 1.0
            work["target_ts"] = work["ts"].shift(-step)
            trainable = work.dropna(subset=FEATURE_COLUMNS + ["target_return", "target_ts"]).copy()
            if len(trainable) < XGB_MIN_ROWS - max_steps:
                raise RuntimeError((tr('برای افق ') + f'{step}' + tr(' داده آموزشی کافی XGBoost باقی نماند.')))

            split = max(300, int(len(trainable) * 0.80))
            split = min(split, len(trainable) - 80)
            train, valid = self._purged_split(trainable, split)

            def fit_and_predict(use_device: str):
                model = self._make_xgb(use_device)
                model.fit(
                    train[FEATURE_COLUMNS].astype(float),
                    train["target_return"].astype(float),
                    eval_set=[(valid[FEATURE_COLUMNS].astype(float), valid["target_return"].astype(float))],
                    verbose=False,
                )
                valid_pred_local = np.asarray(model.predict(valid[FEATURE_COLUMNS].astype(float)), dtype=float)
                final_model = self._make_xgb(use_device)
                final_model.fit(
                    trainable[FEATURE_COLUMNS].astype(float),
                    trainable["target_return"].astype(float),
                    verbose=False,
                )
                return valid_pred_local, float(final_model.predict(latest_x)[0])

            try:
                valid_pred, pred_ret = fit_and_predict(device)
            except Exception as exc:
                if device == "cuda":
                    self.logger.warning(tr('XGBoost CUDA ناموفق بود؛ fallback به CPU | step=%s | error=%r'), step, exc)
                    device = "cpu"
                    self._xgb_device = "cpu"
                    valid_pred, pred_ret = fit_and_predict("cpu")
                else:
                    raise

            y_valid = valid["target_return"].to_numpy(dtype=float)
            mae = float(mean_absolute_error(y_valid, valid_pred))
            direction = float(np.mean((valid_pred >= 0) == (y_valid >= 0)))
            pred_ret = self._clip_return(df, step, pred_ret)
            pred_price = current * (1.0 + pred_ret)

            residuals = y_valid - valid_pred
            n_res = len(residuals)
            cal_n = int(np.clip(round(n_res * CALIBRATION_XGB_SPLIT), 40, max(40, n_res - 20)))
            if cal_n >= n_res:
                cal_n = max(1, n_res - 1)
            cal_mask = valid.iloc[:cal_n]["target_ts"].to_numpy() < valid.iloc[cal_n]["ts"] if cal_n < n_res else np.ones(cal_n, dtype=bool)
            cal_res = residuals[:cal_n][cal_mask]
            if len(cal_res) == 0:
                raise RuntimeError("Insufficient non-overlapping calibration samples")
            test_res = residuals[cal_n:] if cal_n < n_res else residuals
            q10 = float(np.quantile(cal_res, CALIBRATION_Q_LOW))
            q90 = float(np.quantile(cal_res, CALIBRATION_Q_HIGH))
            q10, q90 = min(q10, q90), max(q10, q90)
            coverage = float(np.mean((test_res >= q10) & (test_res <= q90))) if len(test_res) else float("nan")
            lower_ret = pred_ret + q10
            upper_ret = pred_ret + q90
            lower = current * max(0.01, 1.0 + lower_ret)
            upper = current * max(0.01, 1.0 + upper_ret)
            successes = int(np.sum(cal_res > -pred_ret))
            up_prob = float(np.clip((successes + 2.0) / (len(cal_res) + 4.0), 0.03, 0.97))
            results[step] = EnginePoint(
                step=float(step), predicted_return=pred_ret, predicted_price=pred_price,
                lower_price=min(lower, upper), upper_price=max(lower, upper),
                up_probability=up_prob, validation_mae=mae,
                direction_accuracy=direction, validation_samples=len(valid),
                residual_q10=q10, residual_q90=q90, interval_coverage=coverage,
                calibration_samples=len(cal_res),
            )
            if step == 1 or step == max_steps or step % 4 == 0:
                unit = tr('ساعت') if timeframe == "1h" else tr('روز')
                self._emit(progress, (tr('XGBoost • افق Grid ') + f'{step}' + ' ' + f'{unit}' + tr(' آماده شد (') + f'{step}' + '/' + f'{max_steps}' + ')'))
        return results

    def _chronos_curve_once(self, df: pd.DataFrame, symbol: str, timeframe: str,
                            max_steps: int) -> dict[int, EnginePoint]:
        pipeline = self.model_manager.pipeline or self.model_manager.load_local()
        frame = self._chronos_frame(df, symbol, timeframe)
        if len(frame) < 180:
            raise RuntimeError(tr('برای Chronos-2 حداقل ۱۸۰ نقطه منظم لازم است.'))
        freq = "h" if timeframe == "1h" else "D"
        pred_df = pipeline.predict_df(
            frame, prediction_length=max_steps,
            quantile_levels=list(CHRONOS_QUANTILES), id_column="item_id",
            timestamp_column="timestamp", target="close", batch_size=1,
            context_length=min(CHRONOS_CONTEXT_LENGTH, len(frame)), freq=freq,
        )
        if pred_df is None or len(pred_df) < max_steps:
            raise RuntimeError(tr('Chronos-2 خروجی کافی برای کل منحنی پیش\u200cبینی برنگرداند.'))

        current = float(frame.iloc[-1]["close"])
        pred_df = pred_df.reset_index(drop=True).iloc[:max_steps]
        out: dict[int, EnginePoint] = {}
        for idx, row in pred_df.iterrows():
            step = idx + 1
            median = float(row["0.5"] if "0.5" in row else row["predictions"])
            q10 = float(row["0.1"] if "0.1" in row else median)
            q90 = float(row["0.9"] if "0.9" in row else median)
            q10, q90 = min(q10, q90), max(q10, q90)
            pred_ret = self._clip_return(df, step, median / current - 1.0)
            median = current * (1.0 + pred_ret)
            sigma_price = max((q90 - q10) / (2.0 * 1.2815515655446004), current * 1e-6)
            up_prob = float(np.clip(self._normal_cdf((median - current) / sigma_price), 0.03, 0.97))
            out[step] = EnginePoint(
                step=float(step), predicted_return=pred_ret, predicted_price=median,
                lower_price=max(0.01, q10), upper_price=max(q10, q90),
                up_probability=up_prob, validation_mae=float("nan"),
                direction_accuracy=float("nan"), validation_samples=0,
                residual_q10=float("nan"), residual_q90=float("nan"),
                interval_coverage=float("nan"), calibration_samples=0,
            )
        return out

    @staticmethod
    def _snapshot_rows(df: pd.DataFrame) -> list[dict]:
        if df is None or df.empty:
            return []
        rows = []
        for row in df.to_dict(orient="records"):
            clean = {}
            for key, value in row.items():
                if isinstance(value, pd.Timestamp):
                    clean[key] = value.isoformat()
                elif isinstance(value, (np.integer,)):
                    clean[key] = int(value)
                elif isinstance(value, (np.floating, float)):
                    x = float(value)
                    clean[key] = x if np.isfinite(x) else None
                elif pd.isna(value):
                    clean[key] = None
                else:
                    clean[key] = value
            rows.append(clean)
        return rows

    def _capture_market_context(self, symbol: str, analysis_ts: int) -> dict:
        """Snapshot immutable از بازار در همان لحظه شروع تحلیل."""
        minute = self.db.load_candles(
            self.exchange_id, symbol, AUDIT_MINUTE_TIMEFRAME, limit=180
        )
        hourly = self.db.load_candles(
            self.exchange_id, symbol, "1h", limit=REPORT_RECENT_HOURLY_CANDLES
        )
        daily = self.db.load_candles(
            self.exchange_id, symbol, "1d", limit=REPORT_RECENT_DAILY_CANDLES
        )

        def at_or_before(df: pd.DataFrame) -> pd.DataFrame:
            if df is None or df.empty:
                return df
            return df[df["ts"] <= analysis_ts].copy()

        minute = at_or_before(minute)
        hourly = at_or_before(hourly)
        daily = at_or_before(daily)
        indicators = latest_indicator_snapshot(hourly) if not hourly.empty else {}
        indicators = {
            k: (float(v) if v is not None and np.isfinite(float(v)) else None)
            for k, v in indicators.items()
        }

        cols = ["ts", "open", "high", "low", "close", "volume"]
        return {
            "snapshot_frozen": True,
            "captured_at_ts": int(analysis_ts),
            "indicators_latest_hourly": indicators,
            "recent_minute_candles": self._snapshot_rows(minute[cols] if not minute.empty else minute),
            "recent_hourly_candles": self._snapshot_rows(hourly[cols] if not hourly.empty else hourly),
            "recent_daily_candles": self._snapshot_rows(daily[cols] if not daily.empty else daily),
        }

    def _chronos_backtest_curve(self, df: pd.DataFrame, symbol: str, timeframe: str,
                                max_steps: int, latest_ts: int,
                                progress: Callable[[str], None] | None = None) -> dict[int, ChronosMetric]:
        key = (symbol, timeframe, max_steps, latest_ts, CURVE_CHRONOS_BACKTEST_WINDOWS)
        if key in self._chronos_curve_cache:
            return self._chronos_curve_cache[key]

        errors = {i: [] for i in range(1, max_steps + 1)}
        signed_residuals = {i: [] for i in range(1, max_steps + 1)}
        native_hits = {i: [] for i in range(1, max_steps + 1)}
        dirs = {i: [] for i in range(1, max_steps + 1)}
        windows = CURVE_CHRONOS_BACKTEST_WINDOWS
        unit = tr('ساعتی') if timeframe == "1h" else tr('روزانه')

        min_end = max(420, max_steps + 220)
        max_end = len(df) - max_steps
        if max_end < min_end:
            cutoffs = []
        else:
            count = min(windows, max_end - min_end + 1)
            cutoffs = sorted(set(
                int(x) for x in np.linspace(min_end, max_end, num=count)
            ))

        total_cutoffs = len(cutoffs)
        for index, end in enumerate(cutoffs, start=1):
            context = df.iloc[:end].copy()
            source = float(context.iloc[-1]["close"])
            self._emit(
                progress,
                f"Chronos-2 • Backtest {unit} {index}/{total_cutoffs}",
            )
            try:
                curve = self._chronos_curve_once(context, symbol, timeframe, max_steps)
            except Exception:
                self.logger.exception(
                    tr('Backtest منحنی Chronos ناموفق بود | symbol=%s | timeframe=%s | cutoff=%s'),
                    symbol, timeframe, end,
                )
                continue
            for step in range(1, max_steps + 1):
                target_idx = end + step - 1
                if target_idx >= len(df):
                    break
                actual = float(df.iloc[target_idx]["close"])
                actual_ret = actual / source - 1.0
                point = curve[step]
                residual = actual_ret - point.predicted_return
                errors[step].append(abs(residual))
                signed_residuals[step].append(residual)
                native_low_ret = point.lower_price / source - 1.0
                native_high_ret = point.upper_price / source - 1.0
                native_low_ret, native_high_ret = min(native_low_ret, native_high_ret), max(native_low_ret, native_high_ret)
                native_hits[step].append(native_low_ret <= actual_ret <= native_high_ret)
                dirs[step].append((point.predicted_return >= 0) == (actual_ret >= 0))

        metrics: dict[int, ChronosMetric] = {}
        prior = CHRONOS_DIRECTION_PRIOR
        for step in range(1, max_steps + 1):
            n = len(errors[step])
            if n:
                correct = float(np.sum(dirs[step]))
                smoothed_dir = (correct + prior) / (n + 2.0 * prior)
                raw_mae = float(np.mean(errors[step]))
                target_std = self._target_std(df, step)
                smoothed_mae = (n * raw_mae + prior * target_std) / (n + prior)
                residual_arr = np.asarray(signed_residuals[step], dtype=float)
                cal_n = int(np.clip(round(n * CALIBRATION_CHRONOS_SPLIT), 8, max(8, n - 4)))
                if cal_n >= n:
                    cal_n = max(1, n - 1)
                cal_res = residual_arr[:cal_n] if cal_n > 0 else residual_arr
                test_res = residual_arr[cal_n:] if cal_n < n else residual_arr
                empirical_q10 = float(np.quantile(cal_res, CALIBRATION_Q_LOW))
                empirical_q90 = float(np.quantile(cal_res, CALIBRATION_Q_HIGH))
                empirical_q10, empirical_q90 = min(empirical_q10, empirical_q90), max(empirical_q10, empirical_q90)
                reliability_q = len(cal_res) / (len(cal_res) + CALIBRATION_PRIOR_STRENGTH)
                z80 = 1.2815515655446004
                prior_q10, prior_q90 = -z80 * target_std, z80 * target_std
                q10 = reliability_q * empirical_q10 + (1.0 - reliability_q) * prior_q10
                q90 = reliability_q * empirical_q90 + (1.0 - reliability_q) * prior_q90
                q10, q90 = min(q10, q90), max(q10, q90)
                if len(test_res):
                    raw_coverage = float(np.mean((test_res >= q10) & (test_res <= q90)))
                    cov_n = len(test_res)
                    coverage = (cov_n * raw_coverage + CALIBRATION_PRIOR_STRENGTH * 0.80) / (cov_n + CALIBRATION_PRIOR_STRENGTH)
                else:
                    coverage = float(np.mean(native_hits[step])) if native_hits[step] else float("nan")
                metrics[step] = ChronosMetric(
                    smoothed_mae, smoothed_dir, n, residual_q10=q10, residual_q90=q90,
                    interval_coverage=float(coverage), calibration_samples=len(cal_res),
                )
            else:
                metrics[step] = ChronosMetric(
                    float("nan"), float("nan"), 0, residual_q10=float("nan"),
                    residual_q90=float("nan"), interval_coverage=float("nan"), calibration_samples=0,
                )
        self._chronos_curve_cache[key] = metrics
        return metrics

    @staticmethod
    def _lerp(a: float, b: float, w: float) -> float:
        return float(a + (b - a) * w)

    def _interpolate_point(self, curve: dict[int, EnginePoint], position: float,
                           model_current: float, reference_price: float) -> EnginePoint:
        """
        Interpolate روی Grid زمانی واقعی مدل.

        position=0 یعنی Close مرزی کندل منبع (model_source_ts) و position=1
        یعنی اولین Target مستقیم مدل. چون هنگام تحلیل ممکن است کندل منبع هنوز باز باشد،
        برای نقطه صفر از قیمت زنده reference_price استفاده می‌کنیم.
        """
        max_step = max(curve)
        position = float(np.clip(position, 0.0, float(max_step)))
        lo = int(math.floor(position))
        hi = int(math.ceil(position))
        w = 0.0 if hi == lo else float((position - lo) / (hi - lo))

        def rebased(step: int) -> EnginePoint:
            if step == 0:
                first = curve[1]
                return EnginePoint(
                    step=0.0,
                    predicted_return=0.0,
                    predicted_price=reference_price,
                    lower_price=reference_price,
                    upper_price=reference_price,
                    up_probability=0.5,
                    validation_mae=first.validation_mae,
                    direction_accuracy=first.direction_accuracy,
                    validation_samples=first.validation_samples,
                    residual_q10=0.0, residual_q90=0.0,
                    interval_coverage=first.interval_coverage,
                    calibration_samples=first.calibration_samples,
                )
            point = curve[step]
            lower_ret = point.lower_price / model_current - 1.0
            upper_ret = point.upper_price / model_current - 1.0
            return EnginePoint(
                step=float(step),
                predicted_return=point.predicted_return,
                predicted_price=reference_price * (1.0 + point.predicted_return),
                lower_price=max(0.01, reference_price * (1.0 + lower_ret)),
                upper_price=max(0.01, reference_price * (1.0 + upper_ret)),
                up_probability=point.up_probability,
                validation_mae=point.validation_mae,
                direction_accuracy=point.direction_accuracy,
                validation_samples=point.validation_samples,
                residual_q10=point.residual_q10, residual_q90=point.residual_q90,
                interval_coverage=point.interval_coverage,
                calibration_samples=point.calibration_samples,
            )

        a, b = rebased(lo), rebased(hi)
        pred_ret = self._lerp(a.predicted_return, b.predicted_return, w)
        q10 = self._lerp(a.residual_q10, b.residual_q10, w) if (np.isfinite(a.residual_q10) and np.isfinite(b.residual_q10)) else float("nan")
        q90 = self._lerp(a.residual_q90, b.residual_q90, w) if (np.isfinite(a.residual_q90) and np.isfinite(b.residual_q90)) else float("nan")
        if np.isfinite(q10) and np.isfinite(q90):
            lower_price = max(0.01, reference_price * (1.0 + pred_ret + min(q10, q90)))
            upper_price = max(lower_price, reference_price * (1.0 + pred_ret + max(q10, q90)))
        else:
            lower_price = self._lerp(a.lower_price, b.lower_price, w)
            upper_price = self._lerp(a.upper_price, b.upper_price, w)
        cov_values = [x for x in (a.interval_coverage, b.interval_coverage) if np.isfinite(x)]
        coverage = float(np.mean(cov_values)) if cov_values else float("nan")
        return EnginePoint(
            step=position, predicted_return=pred_ret,
            predicted_price=reference_price * (1.0 + pred_ret),
            lower_price=lower_price, upper_price=upper_price,
            up_probability=self._lerp(a.up_probability, b.up_probability, w),
            validation_mae=self._lerp(a.validation_mae, b.validation_mae, w),
            direction_accuracy=self._lerp(a.direction_accuracy, b.direction_accuracy, w),
            validation_samples=int(round(self._lerp(a.validation_samples, b.validation_samples, w))),
            residual_q10=q10, residual_q90=q90, interval_coverage=coverage,
            calibration_samples=int(round(self._lerp(a.calibration_samples, b.calibration_samples, w))),
        )

    def _interpolate_metric(self, metrics: dict[int, ChronosMetric], position: float) -> ChronosMetric:
        # نقطه صفر متریک مستقل ندارد؛ نزدیک‌ترین شواهد معتبر step=1 استفاده می‌شود.
        if position <= 1.0:
            return metrics[1]
        lo = max(1, int(math.floor(position)))
        hi = max(lo, int(math.ceil(position)))
        if hi not in metrics:
            hi = max(metrics)
        if lo not in metrics:
            lo = min(metrics)
        w = 0.0 if hi == lo else float(np.clip((position - lo) / (hi - lo), 0.0, 1.0))
        a, b = metrics[lo], metrics[hi]
        if not np.isfinite(a.mae) or not np.isfinite(b.mae):
            return a if np.isfinite(a.mae) else b
        coverage_values = [x for x in (a.interval_coverage, b.interval_coverage) if np.isfinite(x)]
        return ChronosMetric(
            mae=self._lerp(a.mae, b.mae, w),
            direction_accuracy=self._lerp(a.direction_accuracy, b.direction_accuracy, w),
            samples=int(round(self._lerp(a.samples, b.samples, w))),
            residual_q10=self._lerp(a.residual_q10, b.residual_q10, w),
            residual_q90=self._lerp(a.residual_q90, b.residual_q90, w),
            interval_coverage=float(np.mean(coverage_values)) if coverage_values else float("nan"),
            calibration_samples=int(round(self._lerp(a.calibration_samples, b.calibration_samples, w))),
        )

    @staticmethod
    def _quality(mae: float, direction: float, target_std: float) -> float:
        if not np.isfinite(mae) or not np.isfinite(direction):
            return 0.0
        target_std = max(target_std, 1e-8)
        error_score = math.exp(-mae / target_std)
        direction_score = float(np.clip((direction - 0.48) / 0.20, 0.0, 1.0))
        return 0.62 * error_score + 0.38 * direction_score

    def _target_std(self, df: pd.DataFrame, step: int) -> float:
        step = max(1, int(round(step)))
        vals = (df["close"].shift(-step) / df["close"] - 1.0).dropna()
        vals = vals.tail(min(1600, len(vals)))
        std = float(vals.std()) if len(vals) else float("nan")
        return 0.01 if not np.isfinite(std) or std <= 0 else std

    def _combine(self, xgb: EnginePoint, chronos: EnginePoint | None,
                 chronos_metric: ChronosMetric, df: pd.DataFrame,
                 timeframe: str, requested_step: int, grid_position: float,
                 analysis_ts: int, model_source_ts: int,
                 reference_price: float) -> HorizonForecast:
        target_std = self._target_std(df, int(round(grid_position)))
        xq = self._quality(xgb.validation_mae, xgb.direction_accuracy, target_std)

        cm_ok = (
            chronos is not None
            and chronos_metric.samples > 0
            and np.isfinite(chronos_metric.mae)
            and np.isfinite(chronos_metric.direction_accuracy)
        )

        if chronos is None:
            cw = 0.0
        elif cm_ok:
            reliability = float(np.clip(
                chronos_metric.samples / max(CHRONOS_MATURE_SAMPLES, 1),
                0.0,
                1.0,
            ))
            cq_raw = self._quality(
                chronos_metric.mae,
                chronos_metric.direction_accuracy,
                target_std,
            )
            cq = cq_raw * (0.25 + 0.75 * reliability)
            denom = xq + cq
            cw = 0.20 if denom <= 1e-9 else cq / denom

            if chronos_metric.samples < 12:
                max_w = CHRONOS_WEIGHT_MAX_TINY_SAMPLE
            elif chronos_metric.samples < 24:
                max_w = CHRONOS_WEIGHT_MAX_LOW_SAMPLE
            elif chronos_metric.samples < CHRONOS_MATURE_SAMPLES:
                max_w = CHRONOS_WEIGHT_MAX_DEVELOPING
            else:
                max_w = CHRONOS_WEIGHT_MAX_MATURE
            cw = float(np.clip(cw, CHRONOS_WEIGHT_MIN, max_w))
        else:
            reliability = 0.0
            cw = 0.10

        xw = 1.0 - cw
        if chronos is None:
            pred_ret = xgb.predicted_return
            pred_price = xgb.predicted_price
            up_prob = xgb.up_probability
            agreement = 1.0
            combined_mae = xgb.validation_mae
            combined_dir = xgb.direction_accuracy
            reliability = 1.0
            disagreement = 0.0
            final_q10, final_q90 = xgb.residual_q10, xgb.residual_q90
        else:
            pred_ret = xw * xgb.predicted_return + cw * chronos.predicted_return
            pred_ret = self._clip_return(df, int(round(grid_position)), pred_ret)
            pred_price = reference_price * (1.0 + pred_ret)
            up_prob = float(np.clip(xw * xgb.up_probability + cw * chronos.up_probability, 0.03, 0.97))
            disagreement = abs(xgb.predicted_return - chronos.predicted_return)
            agreement = max(0.0, 1.0 - disagreement / (1.35 * target_std + 1e-9))
            if cm_ok:
                combined_mae = xw * xgb.validation_mae + cw * chronos_metric.mae
                combined_dir = xw * xgb.direction_accuracy + cw * chronos_metric.direction_accuracy
            else:
                combined_mae = xgb.validation_mae
                combined_dir = xgb.direction_accuracy
            if cm_ok and all(np.isfinite(v) for v in (xgb.residual_q10, xgb.residual_q90, chronos_metric.residual_q10, chronos_metric.residual_q90)):
                final_q10 = xw * xgb.residual_q10 + cw * chronos_metric.residual_q10
                final_q90 = xw * xgb.residual_q90 + cw * chronos_metric.residual_q90
            else:
                final_q10, final_q90 = xgb.residual_q10, xgb.residual_q90

        if not np.isfinite(final_q10) or not np.isfinite(final_q90):
            z80 = 1.2815515655446004
            final_q10 = -z80 * max(combined_mae, target_std * 0.25)
            final_q90 = z80 * max(combined_mae, target_std * 0.25)
        final_q10, final_q90 = min(final_q10, final_q90), max(final_q10, final_q90)
        center_shift = 0.5 * (final_q10 + final_q90)
        half_width = 0.5 * (final_q90 - final_q10)
        min_half = CALIBRATION_MAE_HALF_WIDTH_MULT * max(combined_mae, 1e-7)
        disagreement_pad = CALIBRATION_DISAGREEMENT_PADDING * disagreement
        half_width = max(half_width, min_half) + disagreement_pad
        final_q10, final_q90 = center_shift - half_width, center_shift + half_width
        lower = max(0.01, reference_price * (1.0 + pred_ret + final_q10))
        upper = max(lower, reference_price * (1.0 + pred_ret + final_q90))

        quality = self._quality(combined_mae, combined_dir, target_std)
        interval_width = max(upper - lower, 0.0) / max(reference_price, 1e-9)
        interval_score = math.exp(-interval_width / max(2.6 * target_std, 1e-6))
        direction_certainty = abs(up_prob - 0.5) * 2.0
        evidence = 0.62 + 0.38 * float(np.clip(reliability, 0.0, 1.0))

        confidence = 100.0 * (
            0.38 * quality
            + 0.30 * agreement
            + 0.14 * interval_score
            + 0.18 * direction_certainty
        ) * evidence

        # Guardrail: 50/50 و اختلاف شدید نباید Confidence بالا بگیرند.
        if abs(up_prob - 0.5) < 0.05:
            confidence = min(confidence, 42.0)
        elif abs(up_prob - 0.5) < 0.10:
            confidence = min(confidence, 55.0)
        if chronos is not None and agreement < 0.35:
            confidence = min(confidence, 45.0)
        if chronos is not None and chronos_metric.samples < 12:
            confidence = min(confidence, 45.0)
        elif chronos is not None and chronos_metric.samples < 24:
            confidence = min(confidence, 55.0)
        coverage_candidates = [c for c in (xgb.interval_coverage, chronos_metric.interval_coverage if cm_ok else float("nan")) if np.isfinite(c)]
        worst_coverage = min(coverage_candidates) if coverage_candidates else float("nan")
        if np.isfinite(worst_coverage) and worst_coverage < CALIBRATION_MIN_COVERAGE:
            confidence = min(confidence, 40.0)
        confidence = float(np.clip(confidence, 5.0, 88.0))

        period_ms = self._period_ms(timeframe)
        target_ts = analysis_ts + requested_step * period_ms
        unit = "hour" if timeframe == "1h" else "day"
        prefix = "H" if timeframe == "1h" else "D"
        label = f"{requested_step} ساعت" if timeframe == "1h" else f"{requested_step} روز"

        return HorizonForecast(
            horizon_key=f"{prefix}{requested_step:02d}",
            horizon_label_fa=label,
            horizon_unit=unit,
            step=requested_step,
            source_timeframe=timeframe,
            source_ts=analysis_ts,
            target_ts=target_ts,
            current_price=reference_price,
            analysis_ts=analysis_ts,
            model_source_ts=model_source_ts,
            model_grid_position=grid_position,
            target_offset_seconds=(target_ts - analysis_ts) / 1000.0,
            xgboost_price=xgb.predicted_price,
            chronos_price=chronos.predicted_price if chronos is not None else None,
            predicted_price=pred_price,
            predicted_return=pred_ret,
            lower_price=max(0.01, lower),
            upper_price=max(lower, upper),
            up_probability=up_prob,
            confidence=confidence,
            xgboost_weight=xw,
            chronos_weight=cw,
            xgboost_mae=xgb.validation_mae,
            chronos_mae=chronos_metric.mae if cm_ok else None,
            xgboost_direction_accuracy=xgb.direction_accuracy,
            chronos_direction_accuracy=chronos_metric.direction_accuracy if cm_ok else None,
            xgboost_validation_samples=xgb.validation_samples,
            chronos_backtest_samples=chronos_metric.samples if cm_ok else 0,
            xgboost_calibration_samples=xgb.calibration_samples,
            chronos_calibration_samples=chronos_metric.calibration_samples if cm_ok else 0,
            xgboost_interval_coverage=float(xgb.interval_coverage) if np.isfinite(xgb.interval_coverage) else None,
            chronos_interval_coverage=float(chronos_metric.interval_coverage) if cm_ok and np.isfinite(chronos_metric.interval_coverage) else None,
            interval_method="empirical-residual-v1",
            model_name="Ensemble: XGBoost + Chronos-2",
            xgboost_device=self._xgb_device,
            chronos_device=self.model_manager.device,
        )

    def _save_forecast(self, symbol: str, item: HorizonForecast, report_id: str):
        self.db.save_prediction({
            "created_ts": item.analysis_ts,
            "exchange": self.exchange_id,
            "symbol": symbol,
            "horizon": item.horizon_key,
            "source_timeframe": item.source_timeframe,
            "source_ts": item.analysis_ts,
            "source_price": item.current_price,
            "predicted_return": item.predicted_return,
            "predicted_price": item.predicted_price,
            "lower_price": item.lower_price,
            "upper_price": item.upper_price,
            "direction_prob": item.up_probability,
            "confidence": item.confidence,
            "validation_mae": item.xgboost_weight * item.xgboost_mae + item.chronos_weight * (item.chronos_mae or item.xgboost_mae),
            "validation_direction_accuracy": item.xgboost_weight * item.xgboost_direction_accuracy + item.chronos_weight * (item.chronos_direction_accuracy if item.chronos_direction_accuracy is not None else item.xgboost_direction_accuracy),
            "target_ts": item.target_ts,
            "model_name": item.model_name,
            "baseline_predicted_price": item.xgboost_price,
            "chronos_predicted_price": item.chronos_price,
            "chronos_weight": item.chronos_weight,
            "ai_device": item.chronos_device,
            "model_version": "XGBoost 3.0.5 + Chronos-2 | empirical-calibrated-v4",
            "baseline_validation_mae": item.xgboost_mae,
            "chronos_validation_mae": item.chronos_mae,
            "baseline_direction_accuracy": item.xgboost_direction_accuracy,
            "chronos_direction_accuracy": item.chronos_direction_accuracy,
            "xgboost_predicted_price": item.xgboost_price,
            "xgboost_weight": item.xgboost_weight,
            "xgboost_validation_mae": item.xgboost_mae,
            "xgboost_direction_accuracy": item.xgboost_direction_accuracy,
            "horizon_step": item.step,
            "horizon_unit": item.horizon_unit,
            "report_id": report_id,
            "analysis_ts": item.analysis_ts,
            "model_source_ts": item.model_source_ts,
            "model_grid_position": item.model_grid_position,
            "target_offset_seconds": item.target_offset_seconds,
            "xgboost_validation_samples": item.xgboost_validation_samples,
            "chronos_backtest_samples": item.chronos_backtest_samples,
            "evaluation_method": None,
            "interval_method": item.interval_method,
            "xgboost_calibration_samples": item.xgboost_calibration_samples,
            "chronos_calibration_samples": item.chronos_calibration_samples,
            "xgboost_interval_coverage": item.xgboost_interval_coverage,
            "chronos_interval_coverage": item.chronos_interval_coverage,
        })

    def _predict_curve(self, symbol: str, timeframe: str, requested_steps: int, limit: int,
                       report_id: str, analysis_ts: int,
                       progress: Callable[[str], None] | None) -> list[HorizonForecast]:
        df = self.db.load_candles(self.exchange_id, symbol, timeframe, limit=limit)
        period_ms = self._period_ms(timeframe)
        if not df.empty:
            df = df[(df["ts"] + period_ms) <= analysis_ts].copy()
        if len(df) < XGB_MIN_ROWS:
            unit = tr('ساعتی') if timeframe == "1h" else tr('روزانه')
            raise RuntimeError((tr('برای پیش\u200cبینی ') + f'{unit}' + tr(' داده بسته\u200cشده کافی نیست. اکنون ') + f'{len(df)}' + tr(' کندل کامل داریم و حداقل ') + f'{XGB_MIN_ROWS}' + tr(' لازم است.')))
        candle_open_ts = int(df.iloc[-1]["ts"])
        model_source_ts = candle_open_ts + period_ms
        base_offset = (analysis_ts - model_source_ts) / period_ms
        if base_offset >= 2:
            raise RuntimeError(tr("داده بازار قدیمی است؛ ابتدا داده را به‌روز کنید."))
        max_grid_position = requested_steps + base_offset
        raw_max_steps = max(1, int(math.ceil(max_grid_position)) + 1)

        model_current = float(df.iloc[-1]["close"])
        reference_price = self._reference_price(symbol, model_current, analysis_ts)
        self._emit(
            progress,
            (tr('هم\u200cترازی زمانی ') + f'{timeframe}' + tr(': analysis تا Anchor مدل ') + f'{base_offset:+.3f}' + tr(' دوره؛ H/D از زمان واقعی تحلیل محاسبه می\u200cشود.'))
        )

        xgb_curve = self._xgb_curve(df, raw_max_steps, timeframe, progress)
        chronos_curve: dict[int, EnginePoint] | None = None
        chronos_metrics = {
            i: ChronosMetric(float("nan"), float("nan"), 0, residual_q10=float("nan"), residual_q90=float("nan"), interval_coverage=float("nan"), calibration_samples=0)
            for i in range(1, raw_max_steps + 1)
        }

        try:
            if not self.model_manager.ready:
                self.model_manager.ensure_model(progress=progress)
            self._emit(progress, (tr('Chronos-2 • تولید Grid کامل ') + f'{raw_max_steps}' + tr(' مرحله\u200cای...')))
            chronos_curve = self._chronos_curve_once(df, symbol, timeframe, raw_max_steps)
            chronos_metrics = self._chronos_backtest_curve(
                df, symbol, timeframe, raw_max_steps,
                latest_ts=model_source_ts, progress=progress,
            )
        except Exception:
            self.logger.exception(tr('Chronos در منحنی %s در دسترس نبود؛ XGBoost تنها استفاده می\u200cشود.'), timeframe)
            chronos_curve = None

        result: list[HorizonForecast] = []
        for requested_step in range(1, requested_steps + 1):
            grid_position = max(0.0, base_offset + requested_step)
            xgb = self._interpolate_point(xgb_curve, grid_position, model_current, reference_price)
            chronos = (
                self._interpolate_point(chronos_curve, grid_position, model_current, reference_price)
                if chronos_curve else None
            )
            metric = self._interpolate_metric(chronos_metrics, grid_position)
            item = self._combine(
                xgb=xgb, chronos=chronos, chronos_metric=metric, df=df,
                timeframe=timeframe, requested_step=requested_step,
                grid_position=grid_position, analysis_ts=analysis_ts,
                model_source_ts=model_source_ts, reference_price=reference_price,
            )
            self._save_forecast(symbol, item, report_id)
            result.append(item)
        return result

    def predict_all(
        self,
        symbol: str,
        progress: Callable[[str], None] | None = None,
        analysis_ts: int | None = None,
    ) -> ForecastBundle:
        analysis_ts = int(time.time() * 1000) if analysis_ts is None else int(analysis_ts)
        market_context_snapshot = self._capture_market_context(symbol, analysis_ts)
        report_id = f"{int(analysis_ts/1000)}-{uuid.uuid4().hex[:8]}"
        warnings: list[str] = []
        self._emit(progress, tr('شروع تحلیل دو مدلی با مبدأ زمانی واقعی: XGBoost + Chronos-2'))

        hourly = self._predict_curve(
            symbol, "1h", HOURLY_FORECAST_STEPS, XGB_HOURLY_LIMIT,
            report_id, analysis_ts, progress,
        )
        daily = self._predict_curve(
            symbol, "1d", DAILY_FORECAST_STEPS, XGB_DAILY_LIMIT,
            report_id, analysis_ts, progress,
        )

        chronos_available = any(x.chronos_price is not None for x in hourly + daily)
        if chronos_available and any(x.chronos_price is None for x in hourly + daily):
            warnings.append(tr("Chronos-2 برای بخشی از افق‌ها در دسترس نبود."))
        if not chronos_available:
            warnings.append(tr('Chronos-2 در این اجرا در دسترس نبود؛ خروجی\u200cها فقط از XGBoost ساخته شدند.'))

        try:
            xgb_version = metadata.version("xgboost")
        except Exception:
            xgb_version = "unknown"

        self._emit(progress, tr('تحلیل کامل شد: H01 دقیقاً +60 دقیقه و D01 دقیقاً +24 ساعت از زمان تحلیل است.'))
        return ForecastBundle(
            report_id=report_id, created_ts=analysis_ts, symbol=symbol,
            current_price=hourly[0].current_price, hourly=hourly, daily=daily,
            xgboost_device=self._xgb_device, chronos_device=self.model_manager.device,
            model_name=f"Ensemble XGBoost {xgb_version} + Chronos-2 | empirical-calibrated-v4",
            warnings=warnings,
            market_context_snapshot=market_context_snapshot,
        )

from __future__ import annotations

import numpy as np
import pandas as pd


def ema(s: pd.Series, span: int):
    return s.ewm(span=span, adjust=False).mean()


def rsi(close: pd.Series, period: int = 14):
    delta = close.diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    avg_gain = up.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = down.ewm(alpha=1 / period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100 - (100 / (1 + rs))
    return out.fillna(50)


def atr(df: pd.DataFrame, period: int = 14):
    prev = df["close"].shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev).abs(),
        (df["low"] - prev).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    x = df.copy()
    c = x["close"]

    x["ret_1"] = c.pct_change(1)
    x["ret_2"] = c.pct_change(2)
    x["ret_3"] = c.pct_change(3)
    x["ret_7"] = c.pct_change(7)
    x["ret_14"] = c.pct_change(14)

    x["ema_9"] = ema(c, 9)
    x["ema_21"] = ema(c, 21)
    x["ema_50"] = ema(c, 50)
    x["ema_200"] = ema(c, 200)

    x["ema9_ratio"] = c / x["ema_9"] - 1
    x["ema21_ratio"] = c / x["ema_21"] - 1
    x["ema50_ratio"] = c / x["ema_50"] - 1
    x["ema200_ratio"] = c / x["ema_200"] - 1

    x["rsi_14"] = rsi(c, 14)

    macd = ema(c, 12) - ema(c, 26)
    signal = ema(macd, 9)
    x["macd"] = macd
    x["macd_signal"] = signal
    x["macd_hist"] = macd - signal
    x["macd_ratio"] = macd / c.replace(0, np.nan)

    mid = c.rolling(20).mean()
    std = c.rolling(20).std()
    upper = mid + 2 * std
    lower = mid - 2 * std
    x["bb_position"] = (c - lower) / (upper - lower).replace(0, np.nan)
    x["bb_width"] = (upper - lower) / mid.replace(0, np.nan)

    x["atr_14"] = atr(x, 14)
    x["atr_ratio"] = x["atr_14"] / c.replace(0, np.nan)

    x["vol_ma20"] = x["volume"].rolling(20).mean()
    x["volume_ratio"] = x["volume"] / x["vol_ma20"].replace(0, np.nan)

    x["roc_10"] = c.pct_change(10)
    x["volatility_20"] = x["ret_1"].rolling(20).std()
    x["range_ratio"] = (x["high"] - x["low"]) / c.replace(0, np.nan)
    x["body_ratio"] = (x["close"] - x["open"]) / x["open"].replace(0, np.nan)

    return x.replace([np.inf, -np.inf], np.nan)


FEATURE_COLUMNS = [
    "ret_1", "ret_2", "ret_3", "ret_7", "ret_14",
    "ema9_ratio", "ema21_ratio", "ema50_ratio", "ema200_ratio",
    "rsi_14", "macd_ratio", "macd_hist",
    "bb_position", "bb_width", "atr_ratio",
    "volume_ratio", "roc_10", "volatility_20",
    "range_ratio", "body_ratio",
]


def latest_indicator_snapshot(df: pd.DataFrame):
    f = add_features(df).dropna()
    if f.empty:
        return {}
    r = f.iloc[-1]
    return {
        "RSI 14": float(r["rsi_14"]),
        "EMA 9 فاصله": float(r["ema9_ratio"]) * 100,
        "EMA 21 فاصله": float(r["ema21_ratio"]) * 100,
        "EMA 50 فاصله": float(r["ema50_ratio"]) * 100,
        "EMA 200 فاصله": float(r["ema200_ratio"]) * 100,
        "MACD": float(r["macd_ratio"]) * 100,
        "Bollinger موقعیت": float(r["bb_position"]) * 100,
        "ATR": float(r["atr_ratio"]) * 100,
        "نسبت حجم": float(r["volume_ratio"]),
        "نوسان 20 دوره": float(r["volatility_20"]) * 100,
    }

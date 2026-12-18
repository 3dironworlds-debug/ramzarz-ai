from __future__ import annotations

from datetime import datetime, timezone

from .config import APP_VERSION, DB_PATH, EXCHANGE_ID, DATA_SOURCE_STATE_FILE
from .database import Database


def fmt(ts):
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def main():
    print("=" * 72)
    print(f"Ramzarz AI History Verification - v{APP_VERSION}")
    print("=" * 72)
    db = Database(DB_PATH)
    symbol = "BTC/USDT"
    for tf in ("1m", "1h", "1d", "1M"):
        count = db.candle_count(EXCHANGE_ID, symbol, tf)
        first = db.earliest_ts(EXCHANGE_ID, symbol, tf)
        last = db.latest_ts(EXCHANGE_ID, symbol, tf)
        print(f"{tf:>3} | count={count:>8} | first={fmt(first)} | last={fmt(last)}")
    print("-" * 72)
    print(f"Provider state file: {DATA_SOURCE_STATE_FILE}")
    if DATA_SOURCE_STATE_FILE.exists():
        print(DATA_SOURCE_STATE_FILE.read_text(encoding="utf-8", errors="replace"))
    else:
        print("No provider preference saved yet.")
    print("=" * 72)


if __name__ == "__main__":
    main()

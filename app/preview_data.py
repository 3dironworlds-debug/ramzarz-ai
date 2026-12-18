"""Synthetic OHLCV only, strictly separate from a real market database."""
from .verify_calibration import synthetic
from .database import Database


def seed(path, exchange):
    if path.exists():
        raise RuntimeError('Preview database must be new; refusing to overwrite an existing database.')
    db = Database(path)
    for timeframe, period, count in [('1h',3600000,720), ('1d',86400000,720)]:
        df = synthetic(count, period)
        db.upsert_candles((exchange,'BTC/USDT',timeframe,int(r.ts),float(r.open),float(r.high),float(r.low),float(r.close),float(r.volume)) for r in df.itertuples())
    return db

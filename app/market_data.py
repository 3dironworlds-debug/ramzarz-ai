from __future__ import annotations

from .i18n import tr, language, format_number

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

import ccxt

from .config import (
    EXCHANGE_CANDIDATES,
    EXCHANGE_ID,
    EXCHANGE_NAMES_FA,
    TIMEFRAMES,
    AUDIT_MINUTE_LOOKBACK_DAYS,
    DATA_SOURCE_STATE_FILE,
    FULL_HISTORY_DISCOVERY_BATCH_LIMIT,
    FULL_HISTORY_DISCOVERY_MAX_PROBES,
    FULL_HISTORY_FAIL_IF_EMPTY,
)
from .database import Database
from .logging_fa import get_logger


@dataclass
class SyncResult:
    symbol: str
    timeframe: str
    added: int
    first_ts: int | None
    last_ts: int | None
    provider_id: str


class MarketDataService:
    """
    لایه داده با یک شناسه منطقی ثابت در دیتابیس (market_auto)،
    ولی با انتخاب خودکار صرافی عمومی واقعی.
    """

    def __init__(self, db: Database, storage_exchange_id: str = EXCHANGE_ID):
        self.db = db
        self.storage_exchange_id = storage_exchange_id

        self.exchange = None
        self.provider_id: str | None = None
        self.provider_markets = {}
        self.logger = get_logger()
        self.preferred_provider_id = self._load_preferred_provider()

    def _load_preferred_provider(self) -> str | None:
        """آخرین منبع سالم را از اجرای قبلی بازیابی می‌کند."""
        try:
            if not DATA_SOURCE_STATE_FILE.exists():
                return None
            data = json.loads(DATA_SOURCE_STATE_FILE.read_text(encoding="utf-8"))
            provider = data.get("preferred_provider")
            if provider in EXCHANGE_CANDIDATES:
                self.logger.info(
                    tr('منبع ترجیحی ذخیره\u200cشده بازیابی شد | provider=%s'),
                    provider,
                )
                return provider
        except Exception:
            self.logger.exception(tr('خواندن وضعیت منبع داده ناموفق بود.'))
        return None

    def _save_preferred_provider(self, provider_id: str) -> None:
        """منبع سالم را اتمیک ذخیره می‌کند تا اجرای بعدی از همان شروع شود."""
        if provider_id not in EXCHANGE_CANDIDATES:
            return
        try:
            DATA_SOURCE_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = DATA_SOURCE_STATE_FILE.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(
                    {
                        "preferred_provider": provider_id,
                        "updated_ts": int(time.time() * 1000),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            tmp.replace(DATA_SOURCE_STATE_FILE)
            self.preferred_provider_id = provider_id
        except Exception:
            self.logger.exception(
                tr('ذخیره منبع ترجیحی ناموفق بود | provider=%s'),
                provider_id,
            )

    @property
    def exchange_id(self) -> str:
        # سازگاری با بخش‌های قبلی برنامه
        return self.storage_exchange_id

    @property
    def active_provider_name(self) -> str:
        if not self.provider_id:
            return tr('نامشخص')
        return tr(EXCHANGE_NAMES_FA.get(self.provider_id, self.provider_id))

    def _new_exchange(self, provider_id: str):
        exchange_cls = getattr(ccxt, provider_id)
        config = {
            "enableRateLimit": True,
            "timeout": 9000,
        }

        # این پروژه فقط بازار Spot را می‌خواهد.
        if provider_id in {"binance", "okx", "bybit", "kucoin", "gateio"}:
            config["options"] = {"defaultType": "spot"}

        return exchange_cls(config)

    def _select_provider(
        self,
        symbol: str,
        progress: Callable[[str], None] | None = None,
        force_probe: bool = False,
    ):
        # اگر منبع فعلی سالم است و نماد را دارد، همان را نگه می‌داریم تا
        # تاریخچه یک عملیات از یک صرافی واحد ساخته شود.
        if (
            not force_probe
            and self.exchange is not None
            and self.provider_id is not None
            and symbol in self.provider_markets
        ):
            return self.exchange

        errors: list[str] = []

        # اگر قبلاً یک منبع انتخاب شده، ابتدا همان را امتحان می‌کنیم.
        candidates = list(EXCHANGE_CANDIDATES)

        preferred_order = []
        if self.provider_id in candidates:
            preferred_order.append(self.provider_id)
        if (
            self.preferred_provider_id in candidates
            and self.preferred_provider_id not in preferred_order
        ):
            preferred_order.append(self.preferred_provider_id)

        candidates = preferred_order + [
            p for p in candidates if p not in preferred_order
        ]

        for provider_id in candidates:
            provider_fa = tr(EXCHANGE_NAMES_FA.get(provider_id, provider_id))
            msg = (tr('بررسی اتصال به منبع داده ') + f'{provider_fa}' + '...')
            if progress:
                progress(msg)
            self.logger.info(
                tr('آزمایش منبع داده | provider=%s | symbol=%s'),
                provider_id,
                symbol,
            )

            try:
                exchange = self._new_exchange(provider_id)
                markets = exchange.load_markets()

                if not exchange.has.get("fetchOHLCV"):
                    reason = tr('OHLCV پشتیبانی نمی\u200cشود')
                    errors.append(f"{provider_fa}: {reason}")
                    self.logger.warning(
                        tr('منبع کنار گذاشته شد | provider=%s | علت=%s'),
                        provider_id,
                        reason,
                    )
                    continue

                if symbol not in markets:
                    reason = (tr('نماد ') + f'{symbol}' + tr(' موجود نیست'))
                    errors.append(f"{provider_fa}: {reason}")
                    self.logger.warning(
                        tr('نماد در منبع موجود نیست | provider=%s | symbol=%s'),
                        provider_id,
                        symbol,
                    )
                    continue

                self.exchange = exchange
                self.provider_id = provider_id
                self.provider_markets = markets

                selected = (tr('منبع داده فعال: ') + f'{provider_fa}')
                if progress:
                    progress(selected)
                self._save_preferred_provider(provider_id)
                self.logger.info(
                    tr('منبع داده انتخاب شد | provider=%s | symbol=%s | markets=%s'),
                    provider_id,
                    symbol,
                    len(markets),
                )
                return exchange

            except ccxt.BaseError as exc:
                errors.append(f"{provider_fa}: {type(exc).__name__}: {exc}")
                self.logger.warning(
                    tr('اتصال/آماده\u200cسازی منبع داده ناموفق بود | provider=%s | symbol=%s | error=%r'),
                    provider_id,
                    symbol,
                    exc,
                    exc_info=True,
                )
            except Exception as exc:
                errors.append(f"{provider_fa}: {type(exc).__name__}: {exc}")
                self.logger.warning(
                    tr('خطای غیرمنتظره هنگام بررسی منبع داده | provider=%s | symbol=%s | error=%r'),
                    provider_id,
                    symbol,
                    exc,
                    exc_info=True,
                )

        self.exchange = None
        self.provider_id = None
        self.provider_markets = {}

        short_errors = "\n".join(f"• {e}" for e in errors[-5:])
        raise RuntimeError(
            (tr('اتصال به هیچ\u200cیک از منابع عمومی بازار برقرار نشد.\n\nمنابع بررسی\u200cشده: بایننس، اوکی\u200cاکس، بای\u200cبیت، کوکوین و گیت.\nاین وضعیت معمولاً به محدودیت شبکه، فایروال، DNS، VPN/Proxy یا عدم دسترسی موقت سرویس مربوط است.\n\nنتیجه آخرین تلاش\u200cها:\n') + f'{short_errors}')
        )

    def ensure_symbol(
        self,
        symbol: str,
        progress: Callable[[str], None] | None = None,
    ):
        exchange = self._select_provider(symbol, progress=progress)
        if symbol not in self.provider_markets:
            raise ValueError(
                (tr('نماد ') + f'{symbol}' + tr(' در منبع فعال ') + f'{self.active_provider_name}' + tr(' در دسترس نیست.'))
            )
        return exchange

    def fetch_latest_price(
        self,
        symbol: str,
        progress: Callable[[str], None] | None = None,
    ) -> float:
        exchange = self.ensure_symbol(symbol, progress=progress)
        ticker = exchange.fetch_ticker(symbol)
        value = ticker.get("last") or ticker.get("close")
        if value is None:
            raise RuntimeError(tr('قیمت لحظه\u200cای از منبع فعال دریافت نشد.'))
        return float(value)

    def _timeframe_ms(self, timeframe: str) -> int:
        if self.exchange is None:
            raise RuntimeError(tr('منبع داده هنوز انتخاب نشده است.'))
        return int(self.exchange.parse_timeframe(timeframe) * 1000)

    def _fetch_ohlcv_with_retry(
        self,
        symbol: str,
        timeframe: str,
        since: int,
        limit: int,
        progress: Callable[[str], None] | None,
    ):
        if self.exchange is None or self.provider_id is None:
            self.ensure_symbol(symbol, progress=progress)

        last_exc = None
        for attempt in range(1, 5):
            try:
                return self.exchange.fetch_ohlcv(
                    symbol,
                    timeframe=timeframe,
                    since=since,
                    limit=limit,
                )
            except (
                ccxt.NetworkError,
                ccxt.RequestTimeout,
                ccxt.ExchangeNotAvailable,
                ccxt.RateLimitExceeded,
            ) as exc:
                last_exc = exc
                pause = min(7.0, 1.25 * attempt)
                msg = (
                    (tr('اختلال موقت در ') + f'{self.active_provider_name}' + tr('؛ تلاش مجدد ') + f'{attempt}' + tr('/4 پس از ') + f'{pause:.1f}' + tr(' ثانیه'))
                )
                self.logger.warning(
                    "%s | provider=%s | symbol=%s | timeframe=%s | since=%s | error=%r",
                    msg,
                    self.provider_id,
                    symbol,
                    timeframe,
                    since,
                    exc,
                )
                if progress:
                    progress(msg)
                time.sleep(pause)

        if last_exc is not None:
            raise RuntimeError(
                (tr('دریافت داده از ') + f'{self.active_provider_name}' + tr(' پس از ۴ تلاش ناموفق بود. جزئیات فنی در گزارش ثبت شد. خطای آخر: ') + f'{last_exc}')
            ) from last_exc

        raise RuntimeError(tr('دریافت OHLCV بدون خطای مشخص ناموفق بود.'))

    def _probe_history(
        self,
        symbol: str,
        timeframe: str,
        since: int,
    ):
        """Probe کوچک برای کشف محدوده قابل‌دسترسی تاریخچه."""
        return self._fetch_ohlcv_with_retry(
            symbol=symbol,
            timeframe=timeframe,
            since=max(0, int(since)),
            limit=FULL_HISTORY_DISCOVERY_BATCH_LIMIT,
            progress=None,
        )

    def _discover_full_history_start(
        self,
        symbol: str,
        timeframe: str,
        requested_start: int,
        now: int,
        progress: Callable[[str], None] | None = None,
    ) -> int:
        """
        بعضی صرافی‌ها برای since قبل از شروع واقعی بازار Batch خالی می‌دهند.
        با جست‌وجوی دودویی، نخستین ناحیه‌ای را پیدا می‌کنیم که API واقعاً
        از آن داده برمی‌گرداند.
        """
        tf_ms = self._timeframe_ms(timeframe)
        requested_start = max(0, int(requested_start))
        now = int(now)

        self.logger.info(
            tr('کشف شروع تاریخچه | provider=%s | symbol=%s | timeframe=%s | requested=%s'),
            self.provider_id, symbol, timeframe, requested_start,
        )

        first_probe = self._probe_history(symbol, timeframe, requested_start)
        if first_probe:
            resolved = int(first_probe[0][0])
            self.logger.info(
                tr('شروع تاریخچه مستقیماً پیدا شد | timeframe=%s | resolved=%s'),
                timeframe, resolved,
            )
            return resolved

        if progress:
            progress(
                (f'{self.active_provider_name}' + tr(' • کشف ابتدای واقعی تاریخچه ') + tr(TIMEFRAMES[timeframe]['fa']) + '...')
            )

        recent_since = max(requested_start, now - (1000 * tf_ms))
        recent_probe = self._probe_history(symbol, timeframe, recent_since)
        if not recent_probe:
            raise RuntimeError(
                (f'{self.active_provider_name}' + tr(' برای ') + f'{symbol}' + tr(' در تایم\u200cفریم ') + tr(TIMEFRAMES[timeframe]['fa']) + tr(' حتی در بازه اخیر نیز داده\u200cای برنگرداند.'))
            )

        low = requested_start
        high = int(recent_probe[0][0])
        best = high
        probes = 2

        while high - low > tf_ms and probes < FULL_HISTORY_DISCOVERY_MAX_PROBES:
            mid = low + ((high - low) // 2)
            mid = (mid // tf_ms) * tf_ms
            if mid <= low:
                mid = low + tf_ms
            if mid >= high:
                break

            batch = self._probe_history(symbol, timeframe, mid)
            probes += 1
            if batch:
                candidate = int(batch[0][0])
                best = min(best, candidate)
                high = min(high, candidate)
            else:
                low = mid

        final_probe = self._probe_history(symbol, timeframe, max(requested_start, low))
        probes += 1
        if final_probe:
            best = min(best, int(final_probe[0][0]))

        best = max(requested_start, int(best))
        self.logger.info(
            tr('شروع واقعی تاریخچه کشف شد | provider=%s | symbol=%s | timeframe=%s | resolved=%s | probes=%s'),
            self.provider_id, symbol, timeframe, best, probes,
        )

        if progress:
            dt = datetime.fromtimestamp(best / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
            progress((tr('ابتدای تاریخچه ') + tr(TIMEFRAMES[timeframe]['fa']) + tr(' پیدا شد: ') + f'{dt}' + ' UTC'))

        return best

    def sync_timeframe(
        self,
        symbol: str,
        timeframe: str,
        full_history: bool = False,
        progress: Callable[[str], None] | None = None,
    ) -> SyncResult:
        self.ensure_symbol(symbol, progress=progress)

        # برای سازگاری میان صرافی‌ها، 1M مستقیم دریافت نمی‌شود؛
        # کندل ماهانه بعداً از داده روزانه ساخته می‌شود.
        if timeframe == "1M":
            return self._rebuild_monthly_from_daily(symbol, progress)

        tf_ms = self._timeframe_ms(timeframe)
        now = self.exchange.milliseconds()
        latest = self.db.latest_ts(self.storage_exchange_id, symbol, timeframe)

        if timeframe == "1m":
            # دیتای ۱ دقیقه‌ای فقط برای Audit دقیق لازم است؛ تاریخچه عظیم کامل نمی‌گیریم.
            rolling_start = now - (AUDIT_MINUTE_LOOKBACK_DAYS * 24 * 60 * 60 * 1000)
            if latest is not None and latest >= rolling_start:
                since = max(rolling_start, latest - (3 * tf_ms))
            else:
                since = rolling_start
        elif full_history:
            requested_start = self.exchange.parse8601(
                TIMEFRAMES[timeframe]["default_since"]
            )
            since = self._discover_full_history_start(
                symbol=symbol,
                timeframe=timeframe,
                requested_start=requested_start,
                now=now,
                progress=progress,
            )
        elif latest is not None:
            since = max(0, latest - (3 * tf_ms))
        else:
            since = now - (1000 * tf_ms)

        self.logger.info(
            tr('شروع همگام\u200cسازی | provider=%s | dataset=%s | symbol=%s | timeframe=%s | کامل=%s | since=%s | latest_db=%s'),
            self.provider_id,
            self.storage_exchange_id,
            symbol,
            timeframe,
            full_history,
            since,
            latest,
        )

        total = 0
        first_ts = None
        last_ts = None
        safety = 0

        while since < now and safety < 20000:
            safety += 1

            batch = self._fetch_ohlcv_with_retry(
                symbol=symbol,
                timeframe=timeframe,
                since=since,
                limit=1000,
                progress=progress,
            )

            if not batch:
                self.logger.info(
                    tr('منبع Batch خالی برگرداند | provider=%s | symbol=%s | timeframe=%s | since=%s'),
                    self.provider_id,
                    symbol,
                    timeframe,
                    since,
                )
                if (
                    full_history
                    and FULL_HISTORY_FAIL_IF_EMPTY
                    and total == 0
                    and timeframe in {"1h", "1d"}
                ):
                    raise RuntimeError(
                        (tr('منبع ') + f'{self.active_provider_name}' + tr(' پس از کشف ابتدای تاریخچه نیز برای ') + tr(TIMEFRAMES[timeframe]['fa']) + tr(' داده\u200cای برنگرداند. برای جلوگیری از ساخت دیتابیس ناقص، عملیات متوقف شد.'))
                    )
                break

            rows = []
            for item in batch:
                if len(item) < 6:
                    continue
                ts, o, h, l, c, v = item[:6]
                rows.append((
                    self.storage_exchange_id,
                    symbol,
                    timeframe,
                    int(ts),
                    float(o),
                    float(h),
                    float(l),
                    float(c),
                    float(v),
                ))

            if rows:
                self.db.upsert_candles(rows)
                total += len(rows)
                first_ts = rows[0][3] if first_ts is None else first_ts
                last_ts = rows[-1][3]

                msg = (
                    (f'{self.active_provider_name}' + ' • ' + f'{symbol}' + ' • ' + tr(TIMEFRAMES[timeframe]['fa']) + ': ' + f'{total:,}' + tr(' کندل دریافت/بررسی شد'))
                )
                if progress:
                    progress(msg)

                self.logger.info(
                    tr('Batch ذخیره شد | provider=%s | symbol=%s | timeframe=%s | batch=%s | total=%s | first=%s | last=%s'),
                    self.provider_id,
                    symbol,
                    timeframe,
                    len(rows),
                    total,
                    rows[0][3],
                    rows[-1][3],
                )

            newest = int(batch[-1][0])
            next_since = newest + tf_ms

            if next_since <= since:
                self.logger.warning(
                    tr('توقف ایمنی: زمان Batch جلو نرفت | provider=%s | symbol=%s | timeframe=%s | since=%s | newest=%s'),
                    self.provider_id,
                    symbol,
                    timeframe,
                    since,
                    newest,
                )
                break

            since = next_since

            paginate_to_now = full_history or timeframe == "1m"
            if not paginate_to_now:
                break

            # اگر به نزدیکی زمان حال رسیدیم، کار کامل شده است.
            if len(batch) < 1000 and newest >= now - (2 * tf_ms):
                break

        if safety >= 20000:
            self.logger.error(
                tr('توقف ایمنی به علت عبور از سقف Batch | provider=%s | symbol=%s | timeframe=%s'),
                self.provider_id,
                symbol,
                timeframe,
            )

        self.logger.info(
            tr('پایان همگام\u200cسازی | provider=%s | symbol=%s | timeframe=%s | تعداد=%s | first=%s | last=%s'),
            self.provider_id,
            symbol,
            timeframe,
            total,
            first_ts,
            last_ts,
        )

        return SyncResult(
            symbol=symbol,
            timeframe=timeframe,
            added=total,
            first_ts=first_ts,
            last_ts=last_ts,
            provider_id=self.provider_id or "",
        )

    def _rebuild_daily_from_hourly(
        self,
        symbol: str,
        progress: Callable[[str], None] | None = None,
    ) -> SyncResult:
        """Fallback: ساخت کندل روزانه UTC از دیتای ساعتی موجود."""
        df = self.db.load_candles(
            self.storage_exchange_id, symbol, "1h", limit=None
        )
        if df.empty:
            raise RuntimeError(tr('داده ساعتی برای ساخت Fallback روزانه موجود نیست.'))

        d = df.copy()
        d["day_key"] = d["datetime"].dt.strftime("%Y-%m-%d")
        rows = []
        for day_key, group in d.groupby("day_key", sort=True):
            group = group.sort_values("ts")
            day_dt = datetime.strptime(day_key, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            day_ts = int(day_dt.timestamp() * 1000)
            rows.append((
                self.storage_exchange_id, symbol, "1d", day_ts,
                float(group.iloc[0]["open"]),
                float(group["high"].max()),
                float(group["low"].min()),
                float(group.iloc[-1]["close"]),
                float(group["volume"].sum()),
            ))

        self.db.upsert_candles(rows)
        if progress:
            progress((tr('Fallback روزانه از داده ساعتی ساخته شد: ') + f'{len(rows):,}' + tr(' روز')))
        self.logger.warning(
            tr('Fallback 1d از 1h ساخته شد | provider=%s | symbol=%s | days=%s'),
            self.provider_id, symbol, len(rows),
        )
        return SyncResult(
            symbol=symbol, timeframe="1d", added=len(rows),
            first_ts=rows[0][3] if rows else None,
            last_ts=rows[-1][3] if rows else None,
            provider_id=self.provider_id or "",
        )

    def _rebuild_monthly_from_daily(
        self,
        symbol: str,
        progress: Callable[[str], None] | None = None,
    ) -> SyncResult:
        df = self.db.load_candles(
            self.storage_exchange_id,
            symbol,
            "1d",
            limit=None,
        )

        if df.empty:
            raise RuntimeError(
                tr('برای ساخت کندل ماهانه، ابتدا باید داده روزانه دریافت شود.')
            )

        monthly_rows = []
        df = df.copy()
        df["month_key"] = df["datetime"].dt.strftime("%Y-%m")

        for month_key, group in df.groupby("month_key", sort=True):
            group = group.sort_values("ts")
            month_dt = datetime.strptime(month_key, "%Y-%m").replace(tzinfo=timezone.utc)
            month_ts = int(month_dt.timestamp() * 1000)

            monthly_rows.append((
                self.storage_exchange_id,
                symbol,
                "1M",
                month_ts,
                float(group.iloc[0]["open"]),
                float(group["high"].max()),
                float(group["low"].min()),
                float(group.iloc[-1]["close"]),
                float(group["volume"].sum()),
            ))

        self.db.upsert_candles(monthly_rows)

        if progress:
            progress(
                (tr('کندل\u200cهای ماهانه از داده روزانه ساخته شد: ') + f'{len(monthly_rows):,}' + tr(' ماه'))
            )

        first_ts = monthly_rows[0][3] if monthly_rows else None
        last_ts = monthly_rows[-1][3] if monthly_rows else None

        self.logger.info(
            tr('بازسازی ماهانه کامل شد | provider=%s | symbol=%s | months=%s | first=%s | last=%s'),
            self.provider_id,
            symbol,
            len(monthly_rows),
            first_ts,
            last_ts,
        )

        return SyncResult(
            symbol=symbol,
            timeframe="1M",
            added=len(monthly_rows),
            first_ts=first_ts,
            last_ts=last_ts,
            provider_id=self.provider_id or "",
        )

    def sync_symbol(
        self,
        symbol: str,
        full_history: bool = False,
        progress: Callable[[str], None] | None = None,
    ):
        self.logger.info(
            tr('شروع همگام\u200cسازی نماد | symbol=%s | حالت کامل=%s'),
            symbol,
            full_history,
        )

        # انتخاب منبع قبل از شروع دانلود؛ اگر Binance در دسترس نباشد،
        # منبع بعدی به شکل خودکار انتخاب می‌شود.
        self.ensure_symbol(symbol, progress=progress)

        if progress:
            progress(
                (tr('اتصال برقرار شد؛ منبع فعال: ') + f'{self.active_provider_name}')
            )

        results = []

        # ۱ دقیقه فقط یک پنجره ۴۵ روزه نگه می‌دارد تا Forecastها در زمان واقعی
        # با Ground Truth دقیق ارزیابی شوند.
        if progress:
            progress(
                (tr('به\u200cروزرسانی دیتای ۱ دقیقه\u200cای Audit برای ') + f'{symbol}' + '...')
            )
        audit_warning = None
        try:
            results.append(
                self.sync_timeframe(
                    symbol,
                    "1m",
                    full_history=False,
                    progress=progress,
                )
            )
        except Exception as exc:
            audit_warning = (
                tr('دیتای ۱ دقیقه\u200cای Audit در این همگام\u200cسازی در دسترس نبود؛ پیش\u200cبینی ادامه می\u200cیابد اما ارزیابی دقیق Forecastهای سررسیدشده تا همگام\u200cسازی موفق بعدی به تعویق می\u200cافتد.')
            )
            self.logger.exception(tr('همگام\u200cسازی 1m Audit ناموفق بود | symbol=%s'), symbol)
            if progress:
                progress(audit_warning)

        if progress:
            progress(
                (tr('شروع دریافت ') + tr(TIMEFRAMES['1h']['fa']) + tr(' برای ') + f'{symbol}' + tr(' از ') + f'{self.active_provider_name}' + '...')
            )
        results.append(
            self.sync_timeframe(
                symbol, "1h", full_history=full_history, progress=progress
            )
        )

        if progress:
            progress(
                (tr('شروع دریافت ') + tr(TIMEFRAMES['1d']['fa']) + tr(' برای ') + f'{symbol}' + tr(' از ') + f'{self.active_provider_name}' + '...')
            )
        try:
            results.append(
                self.sync_timeframe(
                    symbol, "1d", full_history=full_history, progress=progress
                )
            )
        except Exception:
            self.logger.exception(
                tr('دریافت مستقیم 1d ناموفق بود؛ تلاش برای ساخت از 1h | symbol=%s'),
                symbol,
            )
            if self.db.candle_count(self.storage_exchange_id, symbol, "1h") > 0:
                if progress:
                    progress(tr('دریافت مستقیم روزانه ناموفق بود؛ ساخت روزانه از داده ساعتی...'))
                results.append(self._rebuild_daily_from_hourly(symbol, progress=progress))
            else:
                raise

        if self.db.candle_count(self.storage_exchange_id, symbol, "1d") == 0:
            results.append(self._rebuild_daily_from_hourly(symbol, progress=progress))

        # ماهانه را از روزانه می‌سازیم تا به قابلیت 1M هر صرافی وابسته نباشیم.
        results.append(self._rebuild_monthly_from_daily(symbol, progress=progress))

        self.logger.info(
            tr('همگام\u200cسازی نماد با موفقیت پایان یافت | symbol=%s | provider=%s'),
            symbol,
            self.provider_id,
        )

        return {
            "provider_id": self.provider_id,
            "provider_name": self.active_provider_name,
            "results": results,
            "audit_warning": audit_warning,
        }

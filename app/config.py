from pathlib import Path
import os

APP_NAME = "دیدبان هوشمند بازار رمزارز"
APP_VERSION = "0.3.6"

BASE_DIR = Path(os.environ.get("RAMZARZ_RUNTIME_DIR", Path(__file__).resolve().parents[1])).resolve()
BASE_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
REPORT_DIR = BASE_DIR / "reports"
REPORT_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "market.db"

MODEL_ROOT = BASE_DIR / "models"
MODEL_ROOT.mkdir(exist_ok=True)
CHRONOS_MODEL_DIR = MODEL_ROOT / "chronos-2"
CHRONOS_MODEL_REPO = "amazon/chronos-2"
# پین نسخه برای تکرارپذیری و جلوگیری از تغییر ناخواسته مدل در آینده.
CHRONOS_MODEL_REVISION = "0f8a440441931157957e2be1a9bce66627d99c76"
CHRONOS_WEIGHT_FILE = "model.safetensors"
CHRONOS_WEIGHT_BYTES = 477_930_472
CHRONOS_WEIGHT_SHA256 = "ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42"
CHRONOS_CONTEXT_LENGTH = 2048
CHRONOS_QUANTILES = (0.1, 0.5, 0.9)
CHRONOS_BACKTEST_WINDOWS = 4


# شناسه منطقی دیتاست؛ داده می‌تواند از یکی از چند صرافی عمومی تأمین شود.
EXCHANGE_ID = "market_auto"

# ترتیب انتخاب خودکار منبع داده. اگر یکی روی شبکه کاربر در دسترس نباشد،
# برنامه بدون دخالت کاربر منبع بعدی را امتحان می‌کند.
EXCHANGE_CANDIDATES = ("binance", "okx", "bybit", "kucoin", "gateio")

EXCHANGE_NAMES_FA = {
    "binance": "بایننس",
    "okx": "اوکی‌اکس",
    "bybit": "بای‌بیت",
    "kucoin": "کوکوین",
    "gateio": "گیت",
}

TIMEFRAMES = {
    "1m": {"fa": "۱ دقیقه", "default_since": "2026-01-01T00:00:00Z"},
    "1h": {"fa": "۱ ساعت", "default_since": "2017-01-01T00:00:00Z"},
    "1d": {"fa": "۱ روز", "default_since": "2014-01-01T00:00:00Z"},
    "1M": {"fa": "۱ ماه", "default_since": "2014-01-01T00:00:00Z"},
}

PREDICTION_PROFILES = {
    "hourly": {
        "fa": "ساعتی",
        "timeframe": "1h",
        "steps": 1,
        "min_rows": 350,
        "limit": 6000,
    },
    "daily": {
        "fa": "روزانه",
        "timeframe": "1d",
        "steps": 1,
        "min_rows": 300,
        "limit": 2500,
    },
    "monthly": {
        "fa": "ماهانه",
        "timeframe": "1d",
        "steps": 30,
        "min_rows": 550,
        "limit": 3500,
    },
}

AUTO_REFRESH_MS = 120_000

# پیش‌بینی تفصیلی
HOURLY_FORECAST_STEPS = 24
DAILY_FORECAST_STEPS = 30

# داده آموزشی XGBoost
XGB_HOURLY_LIMIT = 12000
XGB_DAILY_LIMIT = 3000
XGB_MIN_ROWS = 500
XGB_VERSION_PIN = "3.0.5"

# پارامترهای مدل مستقیم XGBoost. برای هر افق یک مدل مستقل ساخته می‌شود.
XGB_PARAMS = {
    "n_estimators": 220,
    "max_depth": 5,
    "learning_rate": 0.035,
    "subsample": 0.88,
    "colsample_bytree": 0.90,
    "min_child_weight": 4.0,
    "reg_alpha": 0.04,
    "reg_lambda": 1.50,
    "objective": "reg:squarederror",
    "tree_method": "hist",
    "random_state": 42,
    "verbosity": 0,
    "n_jobs": 4,
}

# تعداد مبدأهای تاریخی برای سنجش Chronos در هر تایم‌فریم.
CURVE_CHRONOS_BACKTEST_WINDOWS = 32

# گزارش قابل ارسال برای بررسی
REPORT_SCHEMA_VERSION = "ramzarz-ai-analysis-v4"
REPORT_RECENT_HOURLY_CANDLES = 168
REPORT_RECENT_DAILY_CANDLES = 120
REPORT_RECENT_EVALUATIONS = 300


# هم‌ترازی زمانی و ارزیابی دقیق
AUDIT_MINUTE_TIMEFRAME = "1m"
AUDIT_MINUTE_LOOKBACK_DAYS = 45
EVALUATION_MAX_MINUTE_GAP_MS = 75_000
CHRONOS_DIRECTION_PRIOR = 6.0
CHRONOS_RELIABILITY_PRIOR = 16.0
CHRONOS_WEIGHT_MIN = 0.05
CHRONOS_WEIGHT_MAX_TINY_SAMPLE = 0.25
CHRONOS_WEIGHT_MAX_DEVELOPING = 0.48
CHRONOS_MATURE_SAMPLES = 32
CHRONOS_WEIGHT_MAX_LOW_SAMPLE = 0.35
CHRONOS_WEIGHT_MAX_MATURE = 0.62

# پایداری منبع داده و Backfill حرفه‌ای
DATA_SOURCE_STATE_FILE = DATA_DIR / "provider_state.json"
FULL_HISTORY_DISCOVERY_MAX_PROBES = 24
FULL_HISTORY_DISCOVERY_BATCH_LIMIT = 2
FULL_HISTORY_FAIL_IF_EMPTY = True

# کالیبراسیون تجربی بازه پیش‌بینی
CALIBRATION_Q_LOW = 0.10
CALIBRATION_Q_HIGH = 0.90
CALIBRATION_XGB_SPLIT = 0.60
CALIBRATION_CHRONOS_SPLIT = 0.75
CALIBRATION_PRIOR_STRENGTH = 16.0
CALIBRATION_MAE_HALF_WIDTH_MULT = 1.35
CALIBRATION_DISAGREEMENT_PADDING = 0.30
CALIBRATION_MIN_COVERAGE = 0.55

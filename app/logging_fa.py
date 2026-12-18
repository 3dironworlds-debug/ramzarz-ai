from __future__ import annotations

from .i18n import tr, language, format_number

import faulthandler
import logging
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import APP_NAME, APP_VERSION, LOG_DIR

LOG_FILE = LOG_DIR / "ramzarz_ai.log"
FATAL_FILE = LOG_DIR / "fatal_crash.log"

_logger: logging.Logger | None = None
_fault_handle = None


def setup_logging() -> logging.Logger:
    global _logger, _fault_handle

    if _logger is not None:
        return _logger

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("ramzarz_ai")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    if not logger.handlers:
        file_handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)s | %(threadName)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        logger.addHandler(file_handler)

        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s",
            datefmt="%H:%M:%S",
        ))
        logger.addHandler(console_handler)

    try:
        # این فایل برای Crashهای سطح پایین Python/Qt نیز مفید است.
        _fault_handle = open(FATAL_FILE, "a", encoding="utf-8", buffering=1)
        _fault_handle.write(
            (tr('\n\n===== شروع اجرای ') + f'{tr(APP_NAME)}' + tr(' نسخه ') + f'{APP_VERSION}' + ' =====\n')
        )
        _fault_handle.flush()
        faulthandler.enable(file=_fault_handle, all_threads=True)
    except Exception:
        logger.exception(tr('فعال\u200cسازی گزارش Crash سطح پایین ناموفق بود.'))

    _logger = logger
    logger.info("============================================================")
    logger.info(tr('شروع نرم\u200cافزار: %s | نسخه: %s'), tr(APP_NAME), APP_VERSION)
    logger.info(tr('فایل لاگ اصلی: %s'), LOG_FILE)
    logger.info(tr('فایل Crash سطح پایین: %s'), FATAL_FILE)
    return logger


def get_logger() -> logging.Logger:
    return _logger or setup_logging()


def install_exception_hooks() -> None:
    logger = get_logger()

    def sys_hook(exc_type, exc_value, exc_tb):
        logger.critical(
            tr('خطای مدیریت\u200cنشده در Thread اصلی.'),
            exc_info=(exc_type, exc_value, exc_tb),
        )

    sys.excepthook = sys_hook

    # Python 3.8+
    if hasattr(threading, "excepthook"):
        def thread_hook(args):
            logger.critical(
                tr('خطای مدیریت\u200cنشده در Thread پس\u200cزمینه: %s'),
                getattr(args.thread, "name", tr('نامشخص')),
                exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
            )
        threading.excepthook = thread_hook


def install_qt_message_handler() -> None:
    try:
        from PySide6.QtCore import QtMsgType, qInstallMessageHandler
    except Exception:
        return

    logger = get_logger()

    def handler(mode, context, message):
        text = f"Qt: {message}"
        if mode == QtMsgType.QtDebugMsg:
            logger.debug(text)
        elif mode == QtMsgType.QtInfoMsg:
            logger.info(text)
        elif mode == QtMsgType.QtWarningMsg:
            logger.warning(text)
        elif mode == QtMsgType.QtCriticalMsg:
            logger.error(text)
        elif mode == QtMsgType.QtFatalMsg:
            logger.critical(text)
        else:
            logger.info(text)

    qInstallMessageHandler(handler)


def format_exception_fa(prefix: str, exc: BaseException) -> str:
    details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    return (f'{prefix}' + tr('\nنوع خطا: ') + f'{type(exc).__name__}' + tr('\nپیام: ') + f'{exc}' + tr('\n\nجزئیات فنی:\n') + f'{details}')


def read_log_tail(max_chars: int = 120_000) -> str:
    if not LOG_FILE.exists():
        return tr('هنوز گزارشی ثبت نشده است.')
    try:
        data = LOG_FILE.read_text(encoding="utf-8", errors="replace")
        if len(data) > max_chars:
            data = tr('… بخش قدیمی\u200cتر گزارش حذف شده است …\n\n') + data[-max_chars:]
        return data
    except Exception as exc:
        return (tr('خواندن فایل گزارش ناموفق بود: ') + f'{exc}')

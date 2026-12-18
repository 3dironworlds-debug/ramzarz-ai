from __future__ import annotations

from .i18n import tr, language, format_number, save_language, horizon_label

import os
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from PySide6.QtCore import Qt, QThread, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .chart import PriceChart
from .coins import COINS, COIN_BY_SYMBOL
from .config import (
    APP_NAME,
    APP_VERSION,
    AUTO_REFRESH_MS,
    DB_PATH,
    EXCHANGE_ID,
    LOG_DIR,
    REPORT_DIR,
)
from .database import Database
from .indicators import latest_indicator_snapshot
from .logging_fa import LOG_FILE, get_logger, read_log_tail
from .market_data import MarketDataService
from .model_manager import ChronosModelManager
from .predictor import ForecastBundle, HorizonForecast, Predictor
from .report_manager import AnalysisReportManager
from .workers import TaskWorker


def fa_num(value, decimals=2):
    return format_number(value, decimals)


def utc_text(ts_ms: int, compact: bool = False) -> str:
    dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
    return dt.strftime("%m-%d %H:%M UTC" if compact else "%Y-%m-%d %H:%M UTC")


class MetricCard(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        self.title = QLabel(title)
        self.title.setObjectName("CardTitle")
        self.value = QLabel("—")
        self.value.setObjectName("CardValue")
        self.sub = QLabel("")
        self.sub.setObjectName("Muted")
        self.sub.setWordWrap(True)

        layout.addWidget(self.title)
        layout.addWidget(self.value)
        layout.addWidget(self.sub)

    def set_data(self, value: str, sub: str = "", positive: bool | None = None):
        self.value.setText(value)
        self.sub.setText(sub)
        if positive is True:
            self.value.setObjectName("Positive")
        elif positive is False:
            self.value.setObjectName("Negative")
        else:
            self.value.setObjectName("CardValue")
        self.value.style().unpolish(self.value)
        self.value.style().polish(self.value)


class MainWindow(QMainWindow):
    def __init__(self, preview=False):
        super().__init__()

        self.preview = preview
        self.loaded_symbol = None
        self.db = Database(DB_PATH)
        self.data_service = MarketDataService(self.db)
        self.model_manager = ChronosModelManager()
        self.predictor = Predictor(self.db, model_manager=self.model_manager)
        self.report_manager = AnalysisReportManager(self.db)

        self.tasks: dict[str, dict] = {}
        self.last_bundle: ForecastBundle | None = None
        self.last_report_path: Path | None = None
        self.logger = get_logger()

        self.setWindowTitle(f"{tr(APP_NAME)} — {APP_VERSION}")
        self.resize(1560, 940)
        self.setMinimumSize(1240, 800)

        self._build_ui()
        self._build_timer()
        self._load_symbol_data()

        if preview:
            self.timer.stop()
            self.auto_btn.setChecked(False)
            self._toggle_auto()
            for widget in (self.quick_btn, self.full_btn, self.predict_btn, self.audit_btn, self.save_as_btn, self.auto_btn, self.language_combo):
                widget.setEnabled(False)
            self.connection_label.setText(tr('نمونه نمایشی — داده مصنوعی، نه قیمت واقعی'))
            self.ai_status.setText(tr('مدل‌ها در حالت نمایشی اجرا نمی‌شوند.'))
            self.side_status.setText(tr('نمونه نمایشی — داده مصنوعی، نه قیمت واقعی'))
        else:
            QTimer.singleShot(350, self._ensure_ai_model_startup)

    @property
    def symbol(self) -> str:
        return self.coin_combo.currentData()

    def _setup_table(self, table: QTableWidget):
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)

    def _build_ui(self):
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ---------------- Sidebar ----------------
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(285)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 22, 18, 18)
        side.setSpacing(11)

        title = QLabel(tr('دیدبان هوشمند\nبازار رمزارز'))
        title.setObjectName("AppTitle")
        title.setWordWrap(True)
        side.addWidget(title)
        side.addWidget(QLabel(tr('پژوهشی؛ نه توصیه مالی')))
        side.addWidget(QLabel(tr('زبان / Language')))
        self.language_combo = QComboBox()
        self.language_combo.addItem('فارسی', 'fa')
        self.language_combo.addItem('English', 'en')
        self.language_combo.setCurrentIndex(self.language_combo.findData(language()))
        self.language_combo.currentIndexChanged.connect(self._choose_language)
        side.addWidget(self.language_combo)


        self.ai_status = QLabel("AI: ...")
        self.ai_status.setObjectName("Muted")
        self.ai_status.setWordWrap(True)
        side.addWidget(self.ai_status)

        side.addSpacing(8)
        side.addWidget(QLabel(tr('ارز')))

        self.coin_combo = QComboBox()
        for symbol, name_fa, ticker in COINS:
            self.coin_combo.addItem(f"{tr(name_fa)}   {ticker}", symbol)
        self.coin_combo.currentIndexChanged.connect(self._load_symbol_data)
        side.addWidget(self.coin_combo)

        self.quick_btn = QPushButton(tr('به\u200cروزرسانی سریع داده'))
        self.quick_btn.clicked.connect(lambda: self._sync(False))
        side.addWidget(self.quick_btn)

        self.full_btn = QPushButton(tr('دریافت تاریخچه کامل'))
        self.full_btn.clicked.connect(lambda: self._sync(True))
        side.addWidget(self.full_btn)

        self.predict_btn = QPushButton(tr('تحلیل ۲۴ ساعت + ۳۰ روز'))
        self.predict_btn.setObjectName("Primary")
        self.predict_btn.clicked.connect(self._predict_all)
        side.addWidget(self.predict_btn)

        self.audit_btn = QPushButton(tr('ساخت گزارش برای بررسی'))
        self.audit_btn.clicked.connect(self._save_audit_report)
        side.addWidget(self.audit_btn)

        self.save_as_btn = QPushButton(tr('ذخیره آخرین گزارش به...'))
        self.save_as_btn.setEnabled(False)
        self.save_as_btn.clicked.connect(self._save_report_as)
        side.addWidget(self.save_as_btn)

        self.open_reports_btn = QPushButton(tr('باز کردن پوشه گزارش\u200cها'))
        self.open_reports_btn.clicked.connect(self._open_reports_folder)
        side.addWidget(self.open_reports_btn)

        self.auto_btn = QPushButton(tr('پایش خودکار داده: روشن'))
        self.auto_btn.setCheckable(True)
        self.auto_btn.setChecked(True)
        self.auto_btn.clicked.connect(self._toggle_auto)
        side.addWidget(self.auto_btn)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        side.addWidget(self.progress)

        self.side_status = QLabel(tr('آماده'))
        self.side_status.setObjectName("Muted")
        self.side_status.setWordWrap(True)
        side.addWidget(self.side_status)

        side.addStretch(1)


        root_layout.addWidget(sidebar)

        # ---------------- Main content ----------------
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(22, 18, 22, 18)
        content_layout.setSpacing(14)

        top = QHBoxLayout()
        self.market_title = QLabel("—")
        self.market_title.setObjectName("SectionTitle")
        top.addWidget(self.market_title)
        top.addStretch(1)

        self.connection_label = QLabel(tr('● دیتابیس آماده'))
        self.connection_label.setObjectName("Positive")
        top.addWidget(self.connection_label)
        content_layout.addLayout(top)

        cards = QGridLayout()
        cards.setHorizontalSpacing(12)
        cards.setVerticalSpacing(12)

        self.price_card = MetricCard(tr('قیمت آخر'))
        self.h1_card = MetricCard(tr('هدف ۱ ساعت'))
        self.h24_card = MetricCard(tr('هدف ۲۴ ساعت'))
        self.d30_card = MetricCard(tr('هدف ۳۰ روز'))

        cards.addWidget(self.price_card, 0, 0)
        cards.addWidget(self.h1_card, 0, 1)
        cards.addWidget(self.h24_card, 0, 2)
        cards.addWidget(self.d30_card, 0, 3)
        for i in range(4):
            cards.setColumnStretch(i, 1)
        content_layout.addLayout(cards)

        self.tabs = QTabWidget()

        # Dashboard
        dashboard = QWidget()
        dash_layout = QVBoxLayout(dashboard)
        dash_layout.setContentsMargins(12, 12, 12, 12)

        self.chart = PriceChart()
        self.chart.setMinimumHeight(390)
        dash_layout.addWidget(self.chart, 1)

        lower = QHBoxLayout()

        self.indicator_table = QTableWidget(0, 2)
        self.indicator_table.setHorizontalHeaderLabels([tr('اندیکاتور'), tr('مقدار')])
        self._setup_table(self.indicator_table)
        lower.addWidget(self.indicator_table, 2)

        self.key_table = QTableWidget(6, 7)
        self.key_table.setHorizontalHeaderLabels([
            tr('افق'), tr('قیمت هدف'), tr('تغییر'), tr('بازه P10-P90'),
            tr('احتمال صعود'), tr('اطمینان'), tr('وزن Chronos')
        ])
        self._setup_table(self.key_table)
        for r, label in enumerate([tr('۱ ساعت'), tr('۶ ساعت'), tr('۱۲ ساعت'), tr('۲۴ ساعت'), tr('۷ روز'), tr('۳۰ روز')]):
            self.key_table.setItem(r, 0, QTableWidgetItem(label))
        lower.addWidget(self.key_table, 5)
        dash_layout.addLayout(lower)

        # Hourly table
        hourly_tab = QWidget()
        hourly_layout = QVBoxLayout(hourly_tab)
        self.hourly_table = QTableWidget(0, 11)
        self.hourly_table.setHorizontalHeaderLabels([
            tr('افق'), tr('زمان هدف'), "XGBoost", "Chronos", "Ensemble",
            tr('تغییر'), "P10", "P90", tr('احتمال صعود'), tr('اطمینان'), tr('وزن XGB/Chronos')
        ])
        self._setup_table(self.hourly_table)
        hourly_layout.addWidget(self.hourly_table)

        # Daily table
        daily_tab = QWidget()
        daily_layout = QVBoxLayout(daily_tab)
        self.daily_table = QTableWidget(0, 11)
        self.daily_table.setHorizontalHeaderLabels([
            tr('افق'), tr('زمان هدف'), "XGBoost", "Chronos", "Ensemble",
            tr('تغییر'), "P10", "P90", tr('احتمال صعود'), tr('اطمینان'), tr('وزن XGB/Chronos')
        ])
        self._setup_table(self.daily_table)
        daily_layout.addWidget(self.daily_table)

        # AI diagnostics
        ai_tab = QWidget()
        ai_layout = QVBoxLayout(ai_tab)

        self.ai_detail = QLabel("XGBoost —  |  Chronos-2 —")
        self.ai_detail.setWordWrap(True)
        ai_layout.addWidget(self.ai_detail)

        self.ai_compare_table = QTableWidget(6, 9)
        self.ai_compare_table.setHorizontalHeaderLabels([
            tr('افق'), "XGBoost", "Chronos", "Ensemble",
            "XGB MAE", "Chronos MAE", tr('XGB جهت'), tr('Chronos جهت'), tr('وزن\u200cها')
        ])
        self._setup_table(self.ai_compare_table)
        for r, label in enumerate([tr('۱ ساعت'), tr('۶ ساعت'), tr('۲۴ ساعت'), tr('۱ روز'), tr('۷ روز'), tr('۳۰ روز')]):
            self.ai_compare_table.setItem(r, 0, QTableWidgetItem(label))
        ai_layout.addWidget(self.ai_compare_table)
        ai_layout.addStretch(1)

        # History
        history_tab = QWidget()
        history_layout = QVBoxLayout(history_tab)

        self.history_table = QTableWidget(0, 10)
        self.history_table.setHorizontalHeaderLabels([
            tr('زمان'), tr('افق'), tr('قیمت مبنا'), tr('پیش\u200cبینی'), tr('تغییر'),
            tr('اطمینان'), tr('قیمت واقعی'), tr('نتیجه'), "XGB", "Chronos"
        ])
        self._setup_table(self.history_table)
        history_layout.addWidget(self.history_table)

        # DB
        db_tab = QWidget()
        db_layout = QVBoxLayout(db_tab)

        self.db_table = QTableWidget(4, 4)
        self.db_table.setHorizontalHeaderLabels([tr('تایم\u200cفریم'), tr('تعداد کندل'), tr('از'), tr('تا')])
        self._setup_table(self.db_table)
        db_layout.addWidget(self.db_table)
        db_layout.addStretch(1)

        # Logs
        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)

        log_top = QHBoxLayout()
        refresh_log_btn = QPushButton(tr('تازه\u200cسازی گزارش'))
        refresh_log_btn.clicked.connect(self._refresh_log_view)
        log_top.addWidget(refresh_log_btn)

        open_log_btn = QPushButton(tr('باز کردن پوشه گزارش خطا'))
        open_log_btn.clicked.connect(self._open_log_folder)
        log_top.addWidget(open_log_btn)
        log_top.addStretch(1)

        self.log_path_label = QLabel(str(LOG_FILE))
        self.log_path_label.setObjectName("Muted")
        self.log_path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        log_top.addWidget(self.log_path_label)

        log_layout.addLayout(log_top)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setLayoutDirection(Qt.RightToLeft if language() == "fa" else Qt.LeftToRight)
        self.log_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        log_layout.addWidget(self.log_view, 1)

        self.tabs.addTab(dashboard, tr('داشبورد'))
        self.tabs.addTab(hourly_tab, tr('ساعتی ۱ تا ۲۴'))
        self.tabs.addTab(daily_tab, tr('روزانه ۱ تا ۳۰'))
        self.tabs.addTab(ai_tab, tr('هوش مصنوعی'))
        self.tabs.addTab(history_tab, tr('تاریخچه و صحت'))
        self.tabs.addTab(db_tab, tr('دیتابیس'))
        self.tabs.addTab(log_tab, tr('گزارش خطا'))

        content_layout.addWidget(self.tabs, 1)

        root_layout.addWidget(content, 1)
        self.setCentralWidget(root)

        status = QStatusBar()
        self.setStatusBar(status)
        status.showMessage(tr('آماده'))
        self._refresh_log_view()

    def _choose_language(self):
        choice = self.language_combo.currentData()
        if self.tasks:
            QMessageBox.warning(self, tr('زبان رابط کاربری'), tr('در حین انجام عملیات نمی‌توان زبان را تغییر داد.'))
        else:
            try:
                save_language(choice)
                if choice != language():
                    QMessageBox.information(self, tr('زبان رابط کاربری'), tr('برای اعمال زبان انتخاب‌شده، نرم‌افزار را ببندید و دوباره اجرا کنید.'))
                return
            except OSError as exc:
                QMessageBox.warning(self, tr('خطا'), str(exc))
        self.language_combo.blockSignals(True)
        self.language_combo.setCurrentIndex(self.language_combo.findData(language()))
        self.language_combo.blockSignals(False)

    def _build_timer(self):
        self.timer = QTimer(self)
        self.timer.setInterval(AUTO_REFRESH_MS)
        self.timer.timeout.connect(self._auto_tick)
        self.timer.start()

    def _toggle_auto(self):
        if self.auto_btn.isChecked():
            self.auto_btn.setText(tr('پایش خودکار داده: روشن'))
            self.timer.start()
        else:
            self.auto_btn.setText(tr('پایش خودکار داده: خاموش'))
            self.timer.stop()

    def _auto_tick(self):
        if self.tasks:
            return
        self._sync(False, auto_mode=True)

    def _set_busy(self, busy: bool, message: str = ""):
        self.progress.setVisible(busy)
        for w in (
            self.quick_btn,
            self.full_btn,
            self.predict_btn,
            self.coin_combo,
            self.audit_btn,
            self.language_combo,
        ):
            w.setEnabled(not busy)
        if message:
            self.side_status.setText(message)
            self.statusBar().showMessage(message)

    # ------------------------------------------------------------------
    # Background tasks
    # ------------------------------------------------------------------
    def _run_worker(self, fn, args=(), kwargs=None, on_done=None):
        kwargs = kwargs or {}
        task_id = uuid.uuid4().hex[:10]

        thread = QThread(self)
        worker = TaskWorker(task_id, fn, *args, **kwargs)
        worker.moveToThread(thread)

        self.tasks[task_id] = {
            "thread": thread,
            "worker": worker,
            "on_done": on_done,
            "error": False,
        }

        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress)
        worker.result.connect(self._worker_result)
        worker.error.connect(self._worker_error)

        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(lambda tid=task_id: self._thread_finished(tid))
        thread.finished.connect(thread.deleteLater)

        self.logger.info(
            tr('ساخت Task جدید | شناسه=%s | تابع=%s'),
            task_id,
            getattr(fn, "__name__", str(fn)),
        )
        thread.start()

    def _worker_result(self, task_id: str, result):
        task = self.tasks.get(task_id)
        if not task:
            return
        callback = task.get("on_done")
        if callback:
            try:
                callback(result)
            except Exception:
                task["error"] = True
                self.logger.exception(
                    tr('خطا هنگام پردازش نتیجه Task در Thread اصلی | %s'),
                    task_id,
                )
                self._refresh_log_view()
                QMessageBox.critical(
                    self,
                    tr('خطا'),
                    tr('عملیات انجام شد اما هنگام نمایش نتیجه خطایی رخ داد. جزئیات در تب «گزارش خطا» ثبت شده است.'),
                )

    def _worker_error(self, task_id: str, err: str):
        task = self.tasks.get(task_id)
        if task:
            task["error"] = True

        self.logger.error(tr('Task با خطا پایان یافت | %s\n%s'), task_id, err)
        self._set_busy(False)
        self.connection_label.setText(tr('● خطا در اتصال/پردازش'))
        self.connection_label.setObjectName("Negative")
        self.connection_label.style().unpolish(self.connection_label)
        self.connection_label.style().polish(self.connection_label)
        self.side_status.setText(tr('عملیات ناموفق بود؛ گزارش خطا ثبت شد.'))
        self._refresh_log_view()

        short = err.split(tr('جزئیات فنی:'), 1)[0].strip()
        QMessageBox.critical(
            self,
            tr('خطا در عملیات'),
            short
            + tr('\n\nجزئیات کامل در تب «گزارش خطا» و پوشه logs ثبت شده است.'),
        )

    def _thread_finished(self, task_id: str):
        task = self.tasks.pop(task_id, None)
        had_error = bool(task and task.get("error"))
        self.logger.info(
            tr('Thread Task پایان یافت | شناسه=%s | خطا=%s'),
            task_id,
            had_error,
        )
        if not self.tasks:
            self._set_busy(False)
        self._refresh_log_view()

    def _on_progress(self, text: str):
        self.side_status.setText(text)
        self.statusBar().showMessage(text)
        self.logger.debug(tr('پیشرفت عملیات: %s'), text)

    # ------------------------------------------------------------------
    # AI model
    # ------------------------------------------------------------------
    def _ensure_ai_model_startup(self):
        if self.tasks:
            QTimer.singleShot(1200, self._ensure_ai_model_startup)
            return

        status = self.model_manager.status()
        if status.installed and status.ready:
            self._update_ai_status(status)
            return

        self._set_busy(True, tr('آماده\u200cسازی Chronos-2 محلی...'))
        self._run_worker(
            self.model_manager.ensure_model,
            on_done=self._update_ai_status,
        )

    def _update_ai_status(self, status):
        try:
            xgb_device = self.predictor._xgb_device.upper()
        except Exception:
            xgb_device = tr('نامشخص')

        self.ai_status.setText(
            (tr('Chronos-2: آماده • ') + f'{status.device_name}' + tr('\nXGBoost: آماده • ') + f'{xgb_device}')
        )
        self.ai_status.setObjectName("Positive")
        self.ai_status.style().unpolish(self.ai_status)
        self.ai_status.style().polish(self.ai_status)

        self.ai_detail.setText(
            f"Chronos-2 • {status.device_name} • {fa_num(status.size_mb, 1)} MB   |   "
            f"XGBoost • {xgb_device}"
        )

    # ------------------------------------------------------------------
    # Data sync
    # ------------------------------------------------------------------
    def _sync(self, full_history: bool, auto_mode: bool = False):
        if self.tasks:
            return
        self._set_busy(
            True,
            tr('دریافت تاریخچه کامل...')
            if full_history
            else tr('به\u200cروزرسانی داده...'),
        )
        self._run_worker(
            self.data_service.sync_symbol,
            args=(self.symbol, full_history),
            on_done=lambda result: self._after_sync(auto_mode, result),
        )

    def _after_sync(self, auto_mode=False, result=None):
        provider_name = (
            result.get("provider_name")
            if isinstance(result, dict)
            else self.data_service.active_provider_name
        )

        now_ms = int(time.time() * 1000)
        self.db.evaluate_pending_predictions(EXCHANGE_ID, self.symbol, now_ms)

        self.connection_label.setText((tr('● داده به\u200cروز شد • ') + f'{provider_name}'))
        self.connection_label.setObjectName("Positive")
        self.connection_label.style().unpolish(self.connection_label)
        self.connection_label.style().polish(self.connection_label)

        self._load_symbol_data()

        if not auto_mode:
            self.statusBar().showMessage(
                tr('همگام\u200cسازی با موفقیت انجام شد.'),
                6000,
            )

    # ------------------------------------------------------------------
    # Forecast
    # ------------------------------------------------------------------
    def _predict_all(self):
        if self.tasks:
            return

        h = self.db.candle_count(EXCHANGE_ID, self.symbol, "1h")
        d = self.db.candle_count(EXCHANGE_ID, self.symbol, "1d")
        if h < 500 or d < 500:
            QMessageBox.warning(
                self,
                tr('داده ناکافی'),
                tr('برای تحلیل دو مدلی حداقل حدود ۵۰۰ کندل ساعتی و روزانه لازم است.\nابتدا «دریافت تاریخچه کامل» را اجرا کنید.'),
            )
            return

        self._set_busy(
            True,
            tr('تحلیل XGBoost + Chronos-2 برای ۵۴ افق زمانی...'),
        )
        self._run_worker(
            self.predictor.predict_all,
            args=(self.symbol,),
            on_done=self._after_predict,
        )

    def _after_predict(self, bundle: ForecastBundle):
        self.last_bundle = bundle
        self._apply_bundle(bundle)
        self._load_history()

        provider = self.data_service.active_provider_name
        self.last_report_path = self.report_manager.save(
            self.symbol,
            provider,
            bundle=bundle,
        )
        self.save_as_btn.setEnabled(True)
        if bundle.warnings:
            self.side_status.setText("\n".join(bundle.warnings))

        self.statusBar().showMessage(
            (tr('۵۴ پیش\u200cبینی محاسبه شد • گزارش ذخیره شد: ') + f'{self.last_report_path.name}'),
            12000,
        )

    def _set_card_forecast(self, card: MetricCard, item: HorizonForecast):
        positive = item.predicted_return >= 0
        arrow = "▲" if positive else "▼"
        card.set_data(
            f"${fa_num(item.predicted_price, 2)}",
            (f'{arrow}' + ' ' + f'{fa_num(abs(item.predicted_return) * 100, 2)}' + tr('٪ • اطمینان ') + f'{fa_num(item.confidence, 0)}' + tr('٪')),
            positive=positive,
        )

    def _apply_bundle(self, bundle: ForecastBundle):
        self.price_card.set_data(
            f"${fa_num(bundle.current_price, 2)}",
            "",
        )
        self._set_card_forecast(self.h1_card, bundle.hourly[0])
        self._set_card_forecast(self.h24_card, bundle.hourly[23])
        self._set_card_forecast(self.d30_card, bundle.daily[29])

        self._fill_forecast_table(self.hourly_table, bundle.hourly)
        self._fill_forecast_table(self.daily_table, bundle.daily)

        key_items = [
            bundle.hourly[0],
            bundle.hourly[5],
            bundle.hourly[11],
            bundle.hourly[23],
            bundle.daily[6],
            bundle.daily[29],
        ]
        for r, item in enumerate(key_items):
            vals = [
                f"${fa_num(item.predicted_price, 2)}",
                (f'{fa_num(item.predicted_return * 100, 2)}' + tr('٪')),
                f"${fa_num(item.lower_price, 2)} — ${fa_num(item.upper_price, 2)}",
                (f'{fa_num(item.up_probability * 100, 1)}' + tr('٪')),
                (f'{fa_num(item.confidence, 1)}' + tr('٪')),
                (f'{fa_num(item.chronos_weight * 100, 1)}' + tr('٪')),
            ]
            for c, value in enumerate(vals, start=1):
                self.key_table.setItem(r, c, QTableWidgetItem(value))

        ai_items = [
            bundle.hourly[0],
            bundle.hourly[5],
            bundle.hourly[23],
            bundle.daily[0],
            bundle.daily[6],
            bundle.daily[29],
        ]
        for r, item in enumerate(ai_items):
            vals = [
                f"${fa_num(item.xgboost_price, 2)}",
                (
                    f"${fa_num(item.chronos_price, 2)}"
                    if item.chronos_price is not None else "—"
                ),
                f"${fa_num(item.predicted_price, 2)}",
                (f'{fa_num(item.xgboost_mae * 100, 3)}' + tr('٪')),
                (
                    (f'{fa_num(item.chronos_mae * 100, 3)}' + tr('٪'))
                    if item.chronos_mae is not None else "—"
                ),
                (f'{fa_num(item.xgboost_direction_accuracy * 100, 1)}' + tr('٪')),
                (
                    (f'{fa_num(item.chronos_direction_accuracy * 100, 1)}' + tr('٪'))
                    if item.chronos_direction_accuracy is not None else "—"
                ),
                (
                    ('XGB ' + f'{fa_num(item.xgboost_weight * 100, 0)}' + tr('٪ / Chronos ') + f'{fa_num(item.chronos_weight * 100, 0)}' + tr('٪'))
                ),
            ]
            for c, value in enumerate(vals, start=1):
                self.ai_compare_table.setItem(r, c, QTableWidgetItem(value))

        self.ai_detail.setText(
            f"XGBoost • {bundle.xgboost_device.upper()}   |   "
            f"Chronos-2 • {bundle.chronos_device.upper()}"
        )

    def _fill_forecast_table(
        self,
        table: QTableWidget,
        items: list[HorizonForecast],
    ):
        table.setRowCount(len(items))
        for r, item in enumerate(items):
            vals = [
                horizon_label(item.horizon_key),
                utc_text(item.target_ts, compact=True),
                f"${fa_num(item.xgboost_price, 2)}",
                (
                    f"${fa_num(item.chronos_price, 2)}"
                    if item.chronos_price is not None else "—"
                ),
                f"${fa_num(item.predicted_price, 2)}",
                (f'{fa_num(item.predicted_return * 100, 2)}' + tr('٪')),
                f"${fa_num(item.lower_price, 2)}",
                f"${fa_num(item.upper_price, 2)}",
                (f'{fa_num(item.up_probability * 100, 1)}' + tr('٪')),
                (f'{fa_num(item.confidence, 1)}' + tr('٪')),
                (
                    (f'{fa_num(item.xgboost_weight * 100, 0)}' + tr('٪ / ') + f'{fa_num(item.chronos_weight * 100, 0)}' + tr('٪'))
                ),
            ]
            for c, value in enumerate(vals):
                table.setItem(r, c, QTableWidgetItem(value))

    # ------------------------------------------------------------------
    # Reports
    # ------------------------------------------------------------------
    def _save_audit_report(self):
        try:
            provider = self.data_service.active_provider_name
            self.last_report_path = self.report_manager.save(
                self.symbol,
                provider,
                bundle=self.last_bundle,
            )
            self.save_as_btn.setEnabled(True)
            QMessageBox.information(
                self,
                tr('گزارش آماده شد'),
                (tr('گزارش JSON قابل ارسال برای بررسی ذخیره شد:\n\n') + f'{self.last_report_path}'),
            )
        except Exception as exc:
            self.logger.exception(tr('ساخت گزارش بررسی ناموفق بود.'))
            QMessageBox.critical(self, tr('خطا'), (tr('ساخت گزارش ناموفق بود:\n') + f'{exc}'))

    def _save_report_as(self):
        if not self.last_report_path or not self.last_report_path.exists():
            QMessageBox.warning(self, tr('گزارش'), tr('هنوز گزارشی برای ذخیره وجود ندارد.'))
            return

        default_name = self.last_report_path.name
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr('ذخیره گزارش تحلیل'),
            default_name,
            "JSON (*.json)",
        )
        if not path:
            return

        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            if Path(path).resolve() != self.last_report_path.resolve():
                shutil.copy2(self.last_report_path, path)
        except OSError as exc:
            QMessageBox.warning(self, tr('خطا'), tr('ذخیره گزارش ناموفق بود: ') + str(exc))
            return
        self.statusBar().showMessage((tr('گزارش در ') + f'{path}' + tr(' ذخیره شد.')), 7000)

    def _open_reports_folder(self):
        try:
            Path(REPORT_DIR).mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                os.startfile(str(REPORT_DIR))
            else:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(REPORT_DIR)))
        except Exception as exc:
            QMessageBox.warning(
                self,
                tr('خطا'),
                (tr('باز کردن پوشه گزارش\u200cها ناموفق بود:\n') + f'{exc}'),
            )

    # ------------------------------------------------------------------
    # UI data refresh
    # ------------------------------------------------------------------
    def _load_symbol_data(self):
        if not hasattr(self, "coin_combo"):
            return

        symbol = self.symbol
        if self.loaded_symbol != symbol:
            self.loaded_symbol = symbol
            self.last_bundle = None
            self.last_report_path = None
            self.save_as_btn.setEnabled(False)
            for card in (self.h1_card, self.h24_card, self.d30_card):
                card.set_data('—')
            for table in (self.hourly_table, self.daily_table):
                table.setRowCount(0)
            for table in (self.key_table, self.ai_compare_table):
                for row in range(table.rowCount()):
                    for column in range(1, table.columnCount()):
                        table.takeItem(row, column)
        meta = COIN_BY_SYMBOL.get(symbol, {})
        self.market_title.setText(
            f"{tr(meta.get('name_fa', symbol))}  •  {symbol.replace('/', ' / ')}"
        )

        df = self.db.load_candles(EXCHANGE_ID, symbol, "1h", limit=600)
        if not df.empty:
            last = float(df.iloc[-1]["close"])
            self.price_card.set_data(
                f"${fa_num(last, 2)}",
                "",
            )
            self.chart.set_dataframe(df)
            self._fill_indicators(latest_indicator_snapshot(df))
        else:
            self.price_card.set_data(
                "—",
                "",
            )
            self.chart.clear()
            self._fill_indicators({})

        self._load_history()
        self._load_db_stats()

    def _fill_indicators(self, data: dict):
        self.indicator_table.setRowCount(len(data))
        for r, (name, value) in enumerate(data.items()):
            self.indicator_table.setItem(r, 0, QTableWidgetItem(tr(name)))
            self.indicator_table.setItem(r, 1, QTableWidgetItem(fa_num(value, 3)))

    @staticmethod
    def _horizon_label(value: str) -> str:
        return horizon_label(value)

    def _load_history(self):
        if not hasattr(self, "history_table"):
            return

        df = self.db.recent_predictions(self.symbol, 240)
        self.history_table.setRowCount(len(df))

        for r, row in df.iterrows():
            actual_raw = row.get("actual_price")
            result_raw = row.get("direction_correct")

            actual = (
                "—"
                if actual_raw is None or pd.isna(actual_raw)
                else f"${fa_num(actual_raw, 2)}"
            )

            evaluation_method = row.get("evaluation_method")
            if evaluation_method == "legacy_alignment_invalid":
                result = tr('قدیمی • زمان\u200cبندی نامعتبر')
            elif result_raw is None or pd.isna(result_raw):
                result = tr('در انتظار')
            else:
                result = tr('صحیح ✓') if int(result_raw) else tr('خطا ✕')

            xgb_price = row.get("xgboost_predicted_price")
            if xgb_price is None or pd.isna(xgb_price):
                xgb_price = row.get("baseline_predicted_price")

            chrono_price = row.get("chronos_predicted_price")

            values = [
                utc_text(int(row["created_ts"])),
                self._horizon_label(str(row["horizon"])),
                f"${fa_num(row['source_price'], 2)}",
                f"${fa_num(row['predicted_price'], 2)}",
                (f"{fa_num(row['predicted_return'] * 100, 2)}" + tr('٪')),
                (f"{fa_num(row['confidence'], 1)}" + tr('٪')),
                actual,
                result,
                (
                    f"${fa_num(xgb_price, 2)}"
                    if xgb_price is not None and not pd.isna(xgb_price) else "—"
                ),
                (
                    f"${fa_num(chrono_price, 2)}"
                    if chrono_price is not None and not pd.isna(chrono_price) else "—"
                ),
            ]

            for c, value in enumerate(values):
                self.history_table.setItem(r, c, QTableWidgetItem(str(value)))

    def _fmt_ts(self, ts):
        if ts is None:
            return "—"
        return datetime.fromtimestamp(
            ts / 1000,
            tz=timezone.utc,
        ).strftime("%Y-%m-%d")

    def _load_db_stats(self):
        if not hasattr(self, "db_table"):
            return
        stats = self.db.stats(EXCHANGE_ID, self.symbol)
        labels = {"1m": tr('۱ دقیقه (Audit)'), "1h": tr('۱ ساعت'), "1d": tr('۱ روز'), "1M": tr('۱ ماه')}

        for r, tf in enumerate(("1m", "1h", "1d", "1M")):
            s = stats[tf]
            values = [
                labels[tf],
                fa_num(s["count"], 0),
                self._fmt_ts(s["min"]),
                self._fmt_ts(s["max"]),
            ]
            for c, value in enumerate(values):
                self.db_table.setItem(r, c, QTableWidgetItem(value))

    # ------------------------------------------------------------------
    # Logs
    # ------------------------------------------------------------------
    def _refresh_log_view(self):
        if not hasattr(self, "log_view"):
            return
        try:
            self.log_view.setPlainText(read_log_tail())
            cursor = self.log_view.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self.log_view.setTextCursor(cursor)
        except Exception:
            self.logger.exception(tr('تازه\u200cسازی نمای گزارش در UI ناموفق بود.'))

    def closeEvent(self, event):
        if self.tasks:
            QMessageBox.warning(self, tr('خطا'), tr('ابتدا صبر کنید عملیات جاری پایان یابد.'))
            event.ignore()
            return
        self.timer.stop()
        super().closeEvent(event)

    def _open_log_folder(self):
        try:
            Path(LOG_DIR).mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                os.startfile(str(LOG_DIR))
            else:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_DIR)))
        except Exception as exc:
            QMessageBox.warning(
                self,
                tr('خطا'),
                (tr('باز کردن پوشه گزارش ناموفق بود:\n') + f'{exc}'),
            )

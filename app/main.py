import argparse
import sys
from pathlib import Path
from .i18n import tr, select_language
from PySide6.QtCore import Qt, QTimer, QLocale, QTranslator, QLibraryInfo
from PySide6.QtWidgets import QApplication, QMessageBox
from .config import APP_NAME, DB_PATH, EXCHANGE_ID
from .logging_fa import install_exception_hooks, install_qt_message_handler, setup_logging
from .main_window import MainWindow
from .styles import APP_QSS


def main():
    parser = argparse.ArgumentParser(description='Ramzarz AI — cryptocurrency forecasting research')
    parser.add_argument('--language', choices=['fa', 'en'], help='Override the saved interface language for this run')
    parser.add_argument('--preview', action='store_true', help='Offline preview; requires an isolated RAMZARZ_RUNTIME_DIR')
    parser.add_argument('--capture', type=Path, help='Capture the actual Qt preview window to PNG')
    args = parser.parse_args()
    if args.capture and not args.preview:
        parser.error('--capture requires --preview')
    if args.preview:
        import os
        if not os.environ.get('RAMZARZ_RUNTIME_DIR'):
            parser.error('--preview requires an isolated RAMZARZ_RUNTIME_DIR; use app.capture_screenshots')
        from .preview_data import seed
        seed(DB_PATH, EXCHANGE_ID)
    locale = select_language(args.language)
    logger = setup_logging()
    install_exception_hooks()
    install_qt_message_handler()
    app = QApplication([sys.argv[0]])
    app.setApplicationName(tr(APP_NAME))
    app.setLayoutDirection(Qt.RightToLeft if locale == 'fa' else Qt.LeftToRight)
    qt_locale = QLocale("fa_IR" if locale == "fa" else "en_US")
    QLocale.setDefault(qt_locale)
    translator = QTranslator(app)
    if translator.load(qt_locale, "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    app.setStyleSheet(APP_QSS)
    try:
        window = MainWindow(preview=args.preview)
        window.show()
        logger.info(tr('پنجره اصلی نمایش داده شد.'))
        capture_status = [0]
        if args.capture:
            def capture():
                args.capture.parent.mkdir(parents=True, exist_ok=True)
                # This is a real QWidget render, not a generated UI mock-up.
                if not window.grab().save(str(args.capture), 'PNG'):
                    capture_status[0] = 1
                app.quit()
            QTimer.singleShot(1200, capture)
        exit_code = app.exec()
        logger.info(tr('نرم‌افزار با کد خروج %s بسته شد.'), exit_code)
        return capture_status[0] or exit_code
    except Exception:
        logger.exception(tr('خطای بحرانی هنگام ساخت یا اجرای پنجره اصلی.'))
        if not args.preview:
            QMessageBox.critical(None, tr('خطای بحرانی'), tr('یک خطای بحرانی رخ داد. جزئیات در پوشه logs ثبت شده است.'))
        raise


if __name__ == '__main__':
    sys.exit(main())

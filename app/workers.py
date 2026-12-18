from __future__ import annotations

from .i18n import tr, language, format_number

import traceback

from PySide6.QtCore import QObject, Signal, Slot

from .logging_fa import get_logger


class TaskWorker(QObject):
    result = Signal(str, object)
    error = Signal(str, str)
    progress = Signal(str)
    done = Signal(str)

    def __init__(self, task_id: str, fn, *args, **kwargs):
        super().__init__()
        self.task_id = task_id
        self.fn = fn
        self.args = args
        self.kwargs = kwargs

    @Slot()
    def run(self):
        logger = get_logger()
        logger.info(
            tr('شروع وظیفه پس\u200cزمینه | شناسه=%s | تابع=%s'),
            self.task_id,
            getattr(self.fn, "__name__", str(self.fn)),
        )
        try:
            code = getattr(self.fn, "__code__", None)
            if code is not None and "progress" in code.co_varnames:
                self.kwargs["progress"] = self.progress.emit

            output = self.fn(*self.args, **self.kwargs)
            logger.info(tr('وظیفه پس\u200cزمینه با موفقیت تمام شد | شناسه=%s'), self.task_id)
            self.result.emit(self.task_id, output)

        except Exception as exc:
            details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            message = (
                (tr('عملیات با خطا متوقف شد.\nنوع خطا: ') + f'{type(exc).__name__}' + tr('\nپیام: ') + f'{exc}' + tr('\n\nجزئیات فنی:\n') + f'{details}')
            )
            logger.exception(
                tr('خطا در وظیفه پس\u200cزمینه | شناسه=%s | تابع=%s'),
                self.task_id,
                getattr(self.fn, "__name__", str(self.fn)),
            )
            self.error.emit(self.task_id, message)

        finally:
            self.done.emit(self.task_id)

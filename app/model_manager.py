from __future__ import annotations

from .i18n import tr, language, format_number

import hashlib
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from .config import (
    CHRONOS_MODEL_DIR,
    CHRONOS_MODEL_REPO,
    CHRONOS_MODEL_REVISION,
    CHRONOS_WEIGHT_BYTES,
    CHRONOS_WEIGHT_FILE,
    CHRONOS_WEIGHT_SHA256,
)
from .logging_fa import get_logger


@dataclass
class ModelStatus:
    installed: bool
    ready: bool
    downloading: bool
    model_name: str
    local_path: str
    device: str
    device_name: str
    size_mb: float
    error: str = ""


class ChronosModelManager:
    """مدیریت دانلود یک‌باره، اعتبارسنجی و Load محلی Chronos-2."""

    def __init__(self):
        self.model_dir = Path(CHRONOS_MODEL_DIR)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.weight_path = self.model_dir / CHRONOS_WEIGHT_FILE
        self.config_path = self.model_dir / "config.json"
        self.manifest_path = self.model_dir / "local_manifest.json"
        self.pipeline = None
        self.device = "cpu"
        self.device_name = "CPU"
        self.last_error = ""
        self.logger = get_logger()

    def _progress(self, callback: Callable[[str], None] | None, text: str):
        self.logger.info(tr('مدل AI | %s'), text)
        if callback:
            callback(text)

    def _basic_files_ok(self) -> bool:
        if not self.weight_path.is_file() or not self.config_path.is_file():
            return False
        try:
            if self.weight_path.stat().st_size != CHRONOS_WEIGHT_BYTES:
                return False
            return self.config_path.stat().st_size > 100
        except OSError:
            return False

    def _manifest_ok(self) -> bool:
        if not self._basic_files_ok() or not self.manifest_path.is_file():
            return False
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            return (
                data.get("repo") == CHRONOS_MODEL_REPO
                and data.get("revision") == CHRONOS_MODEL_REVISION
                and data.get("weight_sha256") == CHRONOS_WEIGHT_SHA256
                and int(data.get("weight_bytes", 0)) == CHRONOS_WEIGHT_BYTES
            )
        except Exception:
            return False

    @property
    def installed(self) -> bool:
        return self._manifest_ok()

    @property
    def ready(self) -> bool:
        return self.pipeline is not None

    def _sha256(self, path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    def _write_manifest(self):
        payload = {
            "repo": CHRONOS_MODEL_REPO,
            "revision": CHRONOS_MODEL_REVISION,
            "weight_file": CHRONOS_WEIGHT_FILE,
            "weight_bytes": CHRONOS_WEIGHT_BYTES,
            "weight_sha256": CHRONOS_WEIGHT_SHA256,
            "verified_at_unix": int(time.time()),
        }
        self.manifest_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _verify_download(self, progress=None):
        if not self._basic_files_ok():
            raise RuntimeError(
                tr('فایل\u200cهای Chronos-2 ناقص هستند یا اندازه فایل وزن با نسخه مورد انتظار مطابقت ندارد.')
            )

        self._progress(progress, tr('اعتبارسنجی SHA256 مدل Chronos-2...'))
        digest = self._sha256(self.weight_path)
        if digest.lower() != CHRONOS_WEIGHT_SHA256.lower():
            raise RuntimeError(
                tr('SHA256 مدل Chronos-2 صحیح نیست. دانلود احتمالاً ناقص یا خراب شده است.')
            )
        self._write_manifest()
        self._progress(progress, tr('اعتبارسنجی مدل با موفقیت انجام شد.'))

    def _download_once(self, progress=None):
        self._progress(
            progress,
            tr('مدل Chronos-2 روی سیستم پیدا نشد؛ دانلود یک\u200cباره حدود ۴۷۸ مگابایت آغاز شد...'),
        )
        try:
            from huggingface_hub import snapshot_download
        except ImportError as exc:
            raise RuntimeError(
                tr('کتابخانه huggingface-hub نصب نیست. START.bat را یک\u200cبار اجرا کنید.')
            ) from exc

        self.model_dir.mkdir(parents=True, exist_ok=True)
        snapshot_download(
            repo_id=CHRONOS_MODEL_REPO,
            revision=CHRONOS_MODEL_REVISION,
            local_dir=str(self.model_dir),
            allow_patterns=["config.json", "model.safetensors"],
        )
        self._verify_download(progress=progress)
        self._progress(
            progress,
            tr('دانلود Chronos-2 کامل شد؛ از این پس مدل از دیسک محلی بارگذاری می\u200cشود.'),
        )

    def _detect_device(self):
        try:
            import torch
        except ImportError as exc:
            raise RuntimeError(
                tr('PyTorch نصب نیست. برای RTX 3060 فایل START.bat را اجرا کنید.')
            ) from exc

        if torch.cuda.is_available():
            self.device = "cuda"
            self.device_name = torch.cuda.get_device_name(0)
        else:
            self.device = "cpu"
            self.device_name = "CPU"
        return self.device

    def load_local(self, progress=None):
        if self.pipeline is not None:
            return self.pipeline
        if not self.installed:
            raise RuntimeError(tr('مدل محلی Chronos-2 هنوز نصب و تأیید نشده است.'))

        self._detect_device()
        self._progress(
            progress,
            (tr('بارگذاری Chronos-2 از دیسک محلی روی ') + f'{self.device_name}' + '...'),
        )
        try:
            from chronos import BaseChronosPipeline
        except ImportError as exc:
            raise RuntimeError(
                tr('کتابخانه chronos-forecasting نصب نیست. START.bat را یک\u200cبار اجرا کنید.')
            ) from exc

        # مسیر محلی داده می‌شود؛ بنابراین Load مدل نیازمند اینترنت نیست.
        self.pipeline = BaseChronosPipeline.from_pretrained(
            str(self.model_dir),
            device_map=self.device,
            local_files_only=True,
        )
        self._progress(progress, (tr('Chronos-2 آماده است • پردازنده: ') + f'{self.device_name}'))
        return self.pipeline

    def ensure_model(self, progress=None) -> ModelStatus:
        """
        در اولین اجرا مدل را دانلود و اعتبارسنجی می‌کند. در اجراهای بعدی اگر
        Manifest و فایل‌ها سالم باشند هیچ درخواست دانلودی ارسال نمی‌شود.
        """
        self.last_error = ""
        try:
            if not self.installed:
                # اگر فایل‌ها از دانلود قبلی مانده ولی Manifest وجود ندارد، یک بار
                # صحتشان را می‌سنجیم؛ در صورت سالم بودن مجدداً دانلود نمی‌کنیم.
                if self._basic_files_ok():
                    self._verify_download(progress=progress)
                else:
                    self._download_once(progress=progress)
            else:
                self._progress(progress, tr('مدل Chronos-2 قبلاً نصب شده است؛ دانلود مجدد انجام نمی\u200cشود.'))

            self.load_local(progress=progress)
            return self.status()
        except Exception as exc:
            self.last_error = str(exc)
            self.logger.exception(tr('آماده\u200cسازی Chronos-2 ناموفق بود.'))
            raise

    def status(self) -> ModelStatus:
        size_mb = self.weight_path.stat().st_size / (1024 * 1024) if self.weight_path.exists() else 0.0
        return ModelStatus(
            installed=self.installed,
            ready=self.ready,
            downloading=False,
            model_name="Chronos-2 120M",
            local_path=str(self.model_dir),
            device=self.device,
            device_name=self.device_name,
            size_mb=size_mb,
            error=self.last_error,
        )

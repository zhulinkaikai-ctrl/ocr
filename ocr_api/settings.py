from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


DEFAULT_APP_ENV = "dev"
DEFAULT_API_PORT = 8000
DEFAULT_API_PORTS = {
    "dev": 8000,
    "test": 8001,
    "prod": 8002,
}
DEFAULT_MAX_FILE_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_IMAGE_BYTES = DEFAULT_MAX_FILE_BYTES
DEFAULT_OCR_DETECTION_MODEL = "PP-OCRv6_medium_det"
DEFAULT_OCR_RECOGNITION_MODEL = "PP-OCRv6_medium_rec"
DEFAULT_DOCUMENT_CLASSIFIER_MAX_PDF_PAGES = 3
DEFAULT_DOCUMENT_CLASSIFIER_MIN_SCORE = 2
PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class AppSettings:
    """部署相关配置。

    这些值都可以通过环境变量覆盖，方便同一份代码部署到开发机、测试机和生产服务器。
    """

    app_env: str
    api_port: int
    log_level: str
    max_file_bytes: int
    model_cache_dir: Path
    ocr_device: str | None
    ocr_detection_model: str
    ocr_recognition_model: str
    enable_document_type_filter: bool
    document_classifier_max_pdf_pages: int
    document_classifier_min_score: int

    @property
    def max_image_bytes(self) -> int:
        return self.max_file_bytes

    @classmethod
    def from_env(cls) -> "AppSettings":
        """从当前进程环境变量读取配置。"""
        app_env = _app_env()
        return cls(
            app_env=app_env,
            api_port=_api_port(app_env),
            log_level=os.environ.get("LOG_LEVEL", "INFO").strip().upper() or "INFO",
            max_file_bytes=_max_file_bytes(),
            model_cache_dir=_path("MODEL_CACHE_DIR", PROJECT_ROOT / ".paddlex_cache"),
            ocr_device=_optional_text("OCR_DEVICE"),
            ocr_detection_model=_text("OCR_DETECTION_MODEL", DEFAULT_OCR_DETECTION_MODEL),
            ocr_recognition_model=_text("OCR_RECOGNITION_MODEL", DEFAULT_OCR_RECOGNITION_MODEL),
            enable_document_type_filter=_bool("ENABLE_DOCUMENT_TYPE_FILTER", True),
            document_classifier_max_pdf_pages=_positive_int(
                "DOCUMENT_CLASSIFIER_MAX_PDF_PAGES",
                DEFAULT_DOCUMENT_CLASSIFIER_MAX_PDF_PAGES,
            ),
            document_classifier_min_score=_positive_int(
                "DOCUMENT_CLASSIFIER_MIN_SCORE",
                DEFAULT_DOCUMENT_CLASSIFIER_MIN_SCORE,
            ),
        )


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """缓存配置读取结果，避免每次请求都重复解析环境变量。"""
    return AppSettings.from_env()


def clear_settings_cache() -> None:
    """测试或重新加载配置时清空缓存。"""
    get_settings.cache_clear()


def _positive_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} 必须是整数") from exc
    if value <= 0:
        raise ValueError(f"{name} 必须大于 0")
    return value


def _app_env() -> str:
    value = os.environ.get("APP_ENV", DEFAULT_APP_ENV).strip().lower()
    if not value:
        return DEFAULT_APP_ENV
    if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value) is None:
        raise ValueError(
            "APP_ENV 必须是由小写字母、数字和短横线组成的 URL 路径片段"
        )
    return value


def _api_port(app_env: str) -> int:
    default = DEFAULT_API_PORTS.get(app_env, DEFAULT_API_PORT)
    raw = os.environ.get("PORT")
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError("PORT 必须是整数") from exc
    if not 1 <= value <= 65535:
        raise ValueError("PORT 必须在 1 到 65535 之间")
    return value


def _max_file_bytes() -> int:
    if os.environ.get("MAX_FILE_BYTES") is not None:
        return _positive_int("MAX_FILE_BYTES", DEFAULT_MAX_FILE_BYTES)
    return _positive_int("MAX_IMAGE_BYTES", DEFAULT_MAX_FILE_BYTES)


def _bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    raise ValueError(f"{name} 必须是布尔值")


def _path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return Path(value).expanduser()


def _optional_text(name: str) -> str | None:
    value = os.environ.get(name)
    if value is None:
        return None
    value = value.strip()
    return value or None


def _text(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value is None:
        return default
    value = value.strip()
    return value or default

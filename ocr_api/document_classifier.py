from __future__ import annotations

import json
import os
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from .adapter import _configure_paddle_runtime, select_paddle_device
from .settings import get_settings


class DocumentType(StrEnum):
    ID_CARD = "id_card"
    BUSINESS_LICENSE = "business_license"
    INVOICE = "invoice"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class DocumentClassification:
    doc_type: DocumentType
    score: int
    matched_keywords: tuple[str, ...]
    page_index: int | None = None


class UnsupportedDocumentTypeError(ValueError):
    """文件内容不是当前服务允许处理的业务类型。"""


class TextRecognizer(Protocol):
    def extract_text_pages(self, input_path: str | Path, *, file_type: int, max_pages: int) -> list[str]:
        """返回待分类文件的逐页 OCR 文本。"""


KEYWORD_RULES: dict[DocumentType, dict[str, tuple[str, ...]]] = {
    DocumentType.ID_CARD: {
        "strong": ("居民身份证", "公民身份号码", "身份号码"),
        "weak": ("姓名", "性别", "民族", "出生", "住址"),
    },
    DocumentType.BUSINESS_LICENSE: {
        "strong": ("营业执照", "统一社会信用代码"),
        "weak": ("法定代表人", "经营范围", "住所", "注册资本", "成立日期"),
    },
    DocumentType.INVOICE: {
        "strong": ("发票", "发票代码", "发票号码", "价税合计"),
        "weak": ("购买方", "销售方", "税额", "金额", "开票日期"),
    },
}

TEXT_KEYS = {"rec_texts", "text", "ocr_text", "block_content"}
METADATA_KEYS = {
    "input_path",
    "page_index",
    "inputImage",
    "input_image",
    "outputImages",
    "output_images",
    "doc_preprocessor_res",
}


class LightweightTextRecognizer:
    """轻量 PaddleOCR 封装，只抽取识别文本，不做结构化解析。"""

    def __init__(
        self,
        *,
        lang: str = "ch",
        enable_orientation: bool = True,
        text_detection_model_name: str | None = None,
        text_recognition_model_name: str | None = None,
    ):
        settings = get_settings()
        self.lang = lang
        self.enable_orientation = enable_orientation
        self.text_detection_model_name = text_detection_model_name or settings.ocr_detection_model
        self.text_recognition_model_name = text_recognition_model_name or settings.ocr_recognition_model
        self._engine: Any | None = None

    def extract_text_pages(self, input_path: str | Path, *, file_type: int, max_pages: int) -> list[str]:
        engine = self._get_engine()
        result = engine.predict(
            str(input_path),
            use_doc_orientation_classify=self.enable_orientation,
            use_doc_unwarping=False,
            use_textline_orientation=self.enable_orientation,
        )
        page_results = _as_list(result)
        if file_type == 0:
            page_results = page_results[:max_pages]
        elif page_results:
            page_results = page_results[:1]
        return [extract_text_from_ocr_result(item) for item in page_results]

    def _get_engine(self) -> Any:
        if self._engine is not None:
            return self._engine

        _configure_paddle_runtime()

        try:
            from paddleocr import PaddleOCR
        except Exception as exc:
            raise RuntimeError("未安装 PaddleOCR，无法执行文档类型分类。") from exc

        options = {
            "device": select_paddle_device(),
            "enable_mkldnn": False,
            "text_detection_model_name": self.text_detection_model_name,
            "text_recognition_model_name": self.text_recognition_model_name,
            "use_doc_orientation_classify": self.enable_orientation,
            "use_doc_unwarping": False,
            "use_textline_orientation": self.enable_orientation,
        }
        if not self.text_detection_model_name and not self.text_recognition_model_name:
            options["lang"] = self.lang
        self._engine = PaddleOCR(**options)
        return self._engine


class DocumentTypeClassifier:
    def __init__(
        self,
        *,
        text_recognizer: TextRecognizer | None = None,
        max_pdf_pages: int | None = None,
        min_score: int | None = None,
    ):
        settings = get_settings()
        self.text_recognizer = text_recognizer or LightweightTextRecognizer()
        self.max_pdf_pages = max_pdf_pages or settings.document_classifier_max_pdf_pages
        self.min_score = min_score or settings.document_classifier_min_score

    def classify(self, input_path: str | Path, *, file_type: int) -> DocumentClassification:
        max_pages = self.max_pdf_pages if file_type == 0 else 1
        page_texts = self.text_recognizer.extract_text_pages(
            input_path,
            file_type=file_type,
            max_pages=max_pages,
        )
        for page_index, text in enumerate(page_texts[:max_pages]):
            result = classify_text(text, min_score=self.min_score, page_index=page_index)
            if result.doc_type != DocumentType.UNKNOWN:
                return result
        return DocumentClassification(
            doc_type=DocumentType.UNKNOWN,
            score=0,
            matched_keywords=(),
            page_index=None,
        )


def classify_text(
    text: str,
    *,
    min_score: int | None = None,
    page_index: int | None = None,
) -> DocumentClassification:
    threshold = min_score or get_settings().document_classifier_min_score
    normalized_text = normalize_text(text)
    candidates = [
        _score_doc_type(doc_type, normalized_text)
        for doc_type in (
            DocumentType.ID_CARD,
            DocumentType.BUSINESS_LICENSE,
            DocumentType.INVOICE,
        )
    ]
    candidates = [item for item in candidates if item.score >= threshold]
    candidates = [item for item in candidates if _passes_keyword_gate(item)]
    if not candidates:
        return DocumentClassification(DocumentType.UNKNOWN, 0, (), page_index)

    candidates.sort(key=lambda item: (item.score, item.strong_matches), reverse=True)
    winner = candidates[0]
    if len(candidates) > 1:
        runner_up = candidates[1]
        if winner.score == runner_up.score and winner.strong_matches == runner_up.strong_matches:
            return DocumentClassification(DocumentType.UNKNOWN, 0, (), page_index)

    return DocumentClassification(
        doc_type=winner.doc_type,
        score=winner.score,
        matched_keywords=winner.matched_keywords,
        page_index=page_index,
    )


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    return "".join(normalized.split()).lower()


def extract_text_from_ocr_result(result: Any) -> str:
    value = _extract_result_value(result)
    parts: list[str] = []
    _collect_text(value, parts)
    return " ".join(part for part in parts if part)


@dataclass(frozen=True)
class _Score:
    doc_type: DocumentType
    score: int
    strong_matches: int
    weak_matches: int
    matched_keywords: tuple[str, ...]


def _score_doc_type(doc_type: DocumentType, normalized_text: str) -> _Score:
    rules = KEYWORD_RULES[doc_type]
    strong_matches = _matched_keywords(rules["strong"], normalized_text)
    weak_matches = _matched_keywords(rules["weak"], normalized_text)
    return _Score(
        doc_type=doc_type,
        score=len(strong_matches) * 2 + len(weak_matches),
        strong_matches=len(strong_matches),
        weak_matches=len(weak_matches),
        matched_keywords=strong_matches + weak_matches,
    )


def _passes_keyword_gate(score: _Score) -> bool:
    if score.strong_matches > 0:
        return True
    return score.weak_matches >= 3


def _matched_keywords(keywords: Sequence[str], normalized_text: str) -> tuple[str, ...]:
    return tuple(keyword for keyword in keywords if normalize_text(keyword) in normalized_text)


def _extract_result_value(result: Any) -> Any:
    for attr in ("json", "to_json", "to_dict", "dict"):
        if not hasattr(result, attr):
            continue
        value = getattr(result, attr)
        try:
            value = value() if callable(value) else value
        except TypeError:
            continue
        parsed = _parse_json_value(value)
        return value if parsed is None else parsed

    parsed = _parse_json_value(result)
    return result if parsed is None else parsed


def _parse_json_value(value: Any) -> Any | None:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None
    if isinstance(value, Mapping):
        return dict(value)
    return None


def _collect_text(value: Any, parts: list[str]) -> None:
    if value is None:
        return
    if isinstance(value, str):
        if value.strip():
            parts.append(value.strip())
        return
    if isinstance(value, Mapping):
        for key in TEXT_KEYS:
            if key in value:
                _collect_text(value[key], parts)
        for key, item in value.items():
            if key not in TEXT_KEYS and key not in METADATA_KEYS:
                _collect_text(item, parts)
        return
    if isinstance(value, Iterable) and not isinstance(value, (bytes, bytearray, os.PathLike)):
        for item in value:
            _collect_text(item, parts)


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]

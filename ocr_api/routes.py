from __future__ import annotations

import logging
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from .adapter import PaddleOCRAdapter
from .file_loader import (
    FileDownloadError,
    FileInputError,
    infer_serving_file_type,
    load_request_file,
    materialize_file,
)
from .schemas import LayoutParsingRequest
from .serving_response import build_error, build_success


logger = logging.getLogger(__name__)
router = APIRouter()


@lru_cache(maxsize=1)
def get_ocr_adapter() -> PaddleOCRAdapter:
    """返回进程级 OCR 适配器；测试会覆盖这个 FastAPI 依赖。"""
    return PaddleOCRAdapter(lang="ch")


@router.get("/v1/health")
async def health() -> dict[str, int]:
    return {"status": 200}


@router.post("/v1/ocr/recognize")
async def recognize(
    request: LayoutParsingRequest,
    adapter: Annotated[PaddleOCRAdapter, Depends(get_ocr_adapter)],
) -> JSONResponse:
    try:
        uploaded = await load_request_file(request.file, request.fileType)
    except FileInputError:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=build_error(400, "Bad Request"),
        )
    except FileDownloadError:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=build_error(502, "Bad Gateway"),
        )

    try:
        with materialize_file(uploaded) as input_path:
            file_type = request.fileType or infer_serving_file_type(uploaded)
            raw_results = adapter.recognize(input_path)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=build_success(raw_results, file_type),
        )
    except Exception:
        logger.exception("PaddleOCR 识别失败")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error(500, "解析失败"),
        )

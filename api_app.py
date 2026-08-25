from __future__ import annotations

from fastapi import FastAPI

from ocr_api.routes import router
from ocr_api.settings import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    api_prefix = f"/{settings.app_env}"
    app = FastAPI(
        title="OCR API",
        version="0.1.0",
        docs_url=f"{api_prefix}/docs",
        redoc_url=f"{api_prefix}/redoc",
        openapi_url=f"{api_prefix}/openapi.json",
    )
    app.include_router(router, prefix=api_prefix)
    return app


# FastAPI 服务入口。启动命令：
# uvicorn api_app:app --host 0.0.0.0 --port 8000
app = create_app()

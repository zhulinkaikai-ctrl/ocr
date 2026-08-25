from __future__ import annotations

from pydantic import BaseModel, Field


class LayoutParsingRequest(BaseModel):
    """OCR 请求体。"""

    file: str | None = Field(default=None, description="图片/PDF Base64，data URL，或公网 URL")
    fileType: int | None = Field(default=None, description="0 表示 PDF，1 表示图片；为空时按文件内容推断")
    visualize: bool | None = Field(default=None, description="是否返回可视化图片")

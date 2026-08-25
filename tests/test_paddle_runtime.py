from __future__ import annotations
import os
import sys
import json
import base64
from io import BytesIO
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.append(".")

from api_app import app

client = TestClient(app)


def test_recognize_real_image():
    # 这里写项目内图片相对路径
    img_path = Path(__file__).parent / "test_images" / "610a5626d6e2d1bde9b9009c22ea71e.jpg"
    print(f"测试图片路径: {img_path}")
    assert img_path.exists(), f"图片不存在：{img_path}"

    # 读本地文件转base64字符串
    with open(img_path, "rb") as f:
        img_bytes = f.read()
        file_b64 = base64.b64encode(img_bytes).decode("ascii")

    payload = {
        "file": file_b64,
        "fileType": 1,
        "visualize": False
    }

    resp = client.post("/devocr/v1/ocr/recognize", json=payload)
    print(f"status_code: {resp.status_code}")
    print(json.dumps(resp.json(), ensure_ascii=False, indent=2))

    assert resp.status_code == 200
    data = resp.json()


def test_health():
    resp = client.get("/devocr/v1/health")
    print(resp.json())
    assert resp.status_code == 200


if __name__ == "__main__":
    test_health()
    test_recognize_real_image()

"""에셋 추출 — 레이아웃 영역(이미지/표)을 크롭해 PNG 로 저장.

Windows 의 비-ASCII 경로에서도 안전하도록 cv2.imencode + ndarray.tofile 사용.
반환값은 output_dir 기준 상대경로(예: 'assets/page_0001_table_002.png').
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .docmodel import BBox


def crop_bbox(image: np.ndarray, bbox: BBox) -> np.ndarray:
    h, w = image.shape[:2]
    x0 = max(0, int(bbox[0]))
    y0 = max(0, int(bbox[1]))
    x1 = min(w, int(bbox[2]))
    y1 = min(h, int(bbox[3]))
    return image[y0:y1, x0:x1]


def save_crop(
    image: np.ndarray,
    bbox: BBox,
    output_dir: Path,
    page_no: int,
    index: int,
    kind: str,
) -> str | None:
    """크롭 이미지를 assets/ 에 PNG 로 저장하고 상대경로를 반환.

    kind: 'img' | 'table'. 크롭이 비면 None 반환.
    """
    crop = crop_bbox(image, bbox)
    if crop.size == 0:
        return None
    assets_dir = output_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    name = f"page_{page_no:04d}_{kind}_{index:03d}.png"
    ok, buf = cv2.imencode(".png", crop)
    if not ok:
        return None
    buf.tofile(str(assets_dir / name))
    return f"assets/{name}"

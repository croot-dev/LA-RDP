"""문서 로더 디스패처 — 확장자별로 적절한 로더 호출.

각 입력 문서를 OCR 단위(DocPage)들로 변환.
- 이미지/PDF: OCR 대상 이미지
- Office: 네이티브 텍스트(text-only DocPage) + 박힌 이미지(OCR 대상)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from ..config import PipelineConfig
from . import office, pdf


@dataclass
class DocPage:
    name: str
    image: np.ndarray | None        # OCR 대상 BGR 이미지 (없으면 None)
    native_text: str = ""           # 네이티브로 추출한 텍스트 (참고/병합용)


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


def load_document(path: str | Path, cfg: PipelineConfig | None = None) -> list[DocPage]:
    cfg = cfg or PipelineConfig()
    path = Path(path)
    ext = path.suffix.lower()

    if ext == ".pdf":
        return [
            DocPage(name, img, native)
            for name, img, native in pdf.render_pdf(path, cfg.pdf_render_dpi)
        ]

    if ext in IMAGE_EXTS:
        img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"이미지를 읽을 수 없습니다: {path}")
        return [DocPage(path.name, img)]

    if ext == ".docx":
        text, images = office.load_docx(path)
        return _office_pages(text, images)
    if ext == ".xlsx":
        text, images = office.load_xlsx(path)
        return _office_pages(text, images)
    if ext == ".pptx":
        text, images = office.load_pptx(path)
        return _office_pages(text, images)

    raise ValueError(f"지원하지 않는 형식입니다: {ext}")


def _office_pages(
    text: str, images: list[tuple[str, np.ndarray]]
) -> list[DocPage]:
    pages: list[DocPage] = []
    if text.strip():
        pages.append(DocPage(name="native-text", image=None, native_text=text))
    for name, img in images:
        pages.append(DocPage(name=name, image=img))
    return pages

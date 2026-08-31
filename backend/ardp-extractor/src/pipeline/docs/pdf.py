"""PDF 로더 — pypdfium2 로 각 페이지를 이미지로 렌더 (poppler 불필요, 오프라인).

텍스트 레이어(born-digital PDF)가 있으면 OCR 대신 그대로 쓰는 fast-path 를 위해
품질 판정(text_layer_quality)과 영역 위치기반 추출(PdfTextExtractor)을 함께 제공한다.
→ URD-OCR-001
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pypdfium2 as pdfium

_REPLACEMENT = "�"


def text_layer_quality(
    text: str, min_chars: int = 1, max_garbage: float = 0.1
) -> bool:
    """추출된 텍스트 레이어가 '쓸 만한지' 판정.

    - 최소 글자수 미만 → False (스캔본/빈 페이지)
    - '(cid:' 포함 → False (ToUnicode 맵 깨짐: 화면엔 멀쩡해도 추출은 깨짐)
    - 치환문자(U+FFFD)·제어문자 비율이 max_garbage 초과 → False
    False 면 호출부는 OCR 로 폴백한다.
    """
    s = (text or "").strip()
    if len(s) < min_chars:
        return False
    if "(cid:" in s:
        return False
    bad = sum(
        1 for c in s if c == _REPLACEMENT or (ord(c) < 32 and c not in "\t\n\r")
    )
    return (bad / len(s)) <= max_garbage


class PdfTextExtractor:
    """PDF 텍스트 레이어를 페이지/영역 단위로 추출.

    좌표 규약: 입력 bbox 는 렌더 이미지 픽셀(원점=좌상단, dpi 로 스케일).
    pypdfium2 텍스트 좌표는 PDF 포인트(원점=좌하단)라 변환해서 조회한다.
    """

    def __init__(self, path: "str | Path", dpi: int = 200) -> None:
        self._pdf = pdfium.PdfDocument(str(path))
        self.scale = dpi / 72.0

    def __len__(self) -> int:
        return len(self._pdf)

    def page_text(self, index: int) -> str:
        """0-based 페이지 전체 텍스트 레이어."""
        page = self._pdf[index]
        textpage = page.get_textpage()
        try:
            return (textpage.get_text_bounded() or "").strip()
        finally:
            textpage.close()

    def region_text(self, index: int, bbox_px: "list[float]") -> str:
        """영역(이미지 픽셀 bbox=[x0,y0,x1,y1]) 안의 텍스트 레이어 추출."""
        page = self._pdf[index]
        _, height_pt = page.get_size()
        textpage = page.get_textpage()
        try:
            x0, y0, x1, y1 = bbox_px
            left = x0 / self.scale
            right = x1 / self.scale
            # 이미지 y(위→아래) → PDF y(아래→위)
            top = height_pt - (y0 / self.scale)
            bottom = height_pt - (y1 / self.scale)
            txt = textpage.get_text_bounded(
                left=left, bottom=bottom, right=right, top=top
            ) or ""
            return txt.strip()
        finally:
            textpage.close()

    def close(self) -> None:
        self._pdf.close()

    def __enter__(self) -> "PdfTextExtractor":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def render_pdf(path: Path, dpi: int = 200) -> "list[tuple[str, np.ndarray, str]]":
    """PDF -> [(페이지명, BGR이미지, 텍스트레이어)] 리스트.

    스캔 PDF 는 텍스트레이어가 비어 있어 OCR 로 처리된다.
    텍스트레이어가 있으면 참고용으로 함께 반환.
    """
    pages: "list[tuple[str, np.ndarray, str]]" = []
    scale = dpi / 72.0
    pdf = pdfium.PdfDocument(str(path))
    try:
        for i in range(len(pdf)):
            page = pdf[i]
            bitmap = page.render(scale=scale)
            pil = bitmap.to_pil().convert("RGB")
            bgr = np.array(pil)[:, :, ::-1].copy()
            try:
                textpage = page.get_textpage()
                native = textpage.get_text_bounded() or ""
            except Exception:
                native = ""
            pages.append((f"page-{i + 1}", bgr, native.strip()))
    finally:
        pdf.close()
    return pages

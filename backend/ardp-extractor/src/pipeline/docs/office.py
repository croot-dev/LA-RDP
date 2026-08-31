"""Office 문서 로더 — docx/xlsx/pptx.

전략: 네이티브 텍스트는 직접 추출하고, 문서에 박혀 있는 이미지는
OCR 대상으로 함께 반환한다 (스캔 캡처가 들어간 문서 대비).
"""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image


def _blob_to_bgr(blob: bytes) -> np.ndarray | None:
    try:
        pil = Image.open(io.BytesIO(blob)).convert("RGB")
    except Exception:
        return None
    return np.array(pil)[:, :, ::-1].copy()


# ── DOCX ──────────────────────────────────────────────────────
def load_docx(path: Path) -> tuple[str, list[tuple[str, np.ndarray]]]:
    import docx

    doc = docx.Document(str(path))
    texts: list[str] = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                texts.append("\t".join(cells))

    images: list[tuple[str, np.ndarray]] = []
    for i, rel in enumerate(doc.part.rels.values()):
        if "image" in rel.reltype:
            bgr = _blob_to_bgr(rel.target_part.blob)
            if bgr is not None:
                images.append((f"img-{i + 1}", bgr))
    return "\n".join(texts), images


# ── XLSX ──────────────────────────────────────────────────────
def load_xlsx(path: Path) -> tuple[str, list[tuple[str, np.ndarray]]]:
    import openpyxl

    wb = openpyxl.load_workbook(str(path), data_only=True)
    texts: list[str] = []
    images: list[tuple[str, np.ndarray]] = []
    for ws in wb.worksheets:
        texts.append(f"# [Sheet] {ws.title}")
        for row in ws.iter_rows(values_only=True):
            cells = [str(c) for c in row if c is not None]
            if cells:
                texts.append("\t".join(cells))
        for j, img in enumerate(getattr(ws, "_images", [])):
            try:
                blob = img._data() if callable(img._data) else img.ref
                bgr = _blob_to_bgr(blob if isinstance(blob, bytes) else blob.read())
            except Exception:
                bgr = None
            if bgr is not None:
                images.append((f"{ws.title}/img-{j + 1}", bgr))
    return "\n".join(texts), images


# ── PPTX ──────────────────────────────────────────────────────
def load_pptx(path: Path) -> tuple[str, list[tuple[str, np.ndarray]]]:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    prs = Presentation(str(path))
    texts: list[str] = []
    images: list[tuple[str, np.ndarray]] = []
    for si, slide in enumerate(prs.slides):
        texts.append(f"# [Slide {si + 1}]")
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                texts.append(shape.text_frame.text)
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    bgr = _blob_to_bgr(shape.image.blob)
                except Exception:
                    bgr = None
                if bgr is not None:
                    images.append((f"slide-{si + 1}/img-{len(images) + 1}", bgr))
    return "\n".join(texts), images

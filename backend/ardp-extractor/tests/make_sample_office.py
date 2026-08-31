"""docx/xlsx/pptx 샘플 생성 — 네이티브 텍스트 + 박힌 한글 이미지(OCR 대상)."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
INP = ROOT / "data" / "input"
FONT = r"C:\Windows\Fonts\malgun.ttf"


def korean_image_bytes(text: str) -> bytes:
    img = Image.new("RGB", (640, 120), "white")
    d = ImageDraw.Draw(img)
    d.text((20, 35), text, fill="black", font=ImageFont.truetype(FONT, 40))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_docx() -> None:
    import docx

    doc = docx.Document()
    doc.add_heading("내부망 문서 OCR 테스트 (DOCX)", level=1)
    doc.add_paragraph("이 문단은 네이티브 텍스트입니다. Hello 123.")
    t = doc.add_table(rows=2, cols=2)
    t.rows[0].cells[0].text = "항목"
    t.rows[0].cells[1].text = "값"
    t.rows[1].cells[0].text = "금액"
    t.rows[1].cells[1].text = "1,000,000원"
    img_path = INP / "_tmp_docx_img.png"
    img_path.write_bytes(korean_image_bytes("문서 안의 스캔 이미지 OCR"))
    doc.add_picture(str(img_path))
    doc.save(str(INP / "sample.docx"))
    img_path.unlink()


def make_xlsx() -> None:
    import openpyxl
    from openpyxl.drawing.image import Image as XLImage

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "보고서"
    ws["A1"], ws["B1"] = "제품", "수량"
    ws["A2"], ws["B2"] = "MLCC", 1250000
    img_path = INP / "_tmp_xlsx_img.png"
    img_path.write_bytes(korean_image_bytes("엑셀 이미지 한글 OCR 456"))
    ws.add_image(XLImage(str(img_path)), "A5")
    wb.save(str(INP / "sample.xlsx"))
    # openpyxl 은 저장 시 이미지를 zip 에 복사하므로 임시파일 삭제 가능
    img_path.unlink()


def make_pptx() -> None:
    from pptx import Presentation
    from pptx.util import Inches

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "발표자료 OCR 테스트 (PPTX)"
    img_path = INP / "_tmp_pptx_img.png"
    img_path.write_bytes(korean_image_bytes("슬라이드 이미지 텍스트 789"))
    slide.shapes.add_picture(str(img_path), Inches(1), Inches(2), width=Inches(6))
    prs.save(str(INP / "sample.pptx"))
    img_path.unlink()


if __name__ == "__main__":
    INP.mkdir(parents=True, exist_ok=True)
    make_docx()
    make_xlsx()
    make_pptx()
    print("생성 완료:", "sample.docx, sample.xlsx, sample.pptx")

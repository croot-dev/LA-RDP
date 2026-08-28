"""합성 한글/영문 이미지를 텍스트 레이어 없는 '스캔형' 다중 페이지 PDF로 저장."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT = r"C:\Windows\Fonts\malgun.ttf"

PAGES = [
    [
        "내부망 문서 OCR 파이프라인",
        "PP-OCRv5 + ONNX Runtime (CPU)",
        "1 페이지: 한글과 English 혼합 123",
        "서울특별시 영등포구 여의도동",
    ],
    [
        "2 페이지 스캔 문서 예시",
        "계약서 번호: ABC-2026-0042",
        "금액: 1,250,000 원",
        "담당자: 홍길동 (Hong Gil-dong)",
    ],
]


def render_page(lines: list[str]) -> Image.Image:
    W, H = 1000, 700
    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)
    title = ImageFont.truetype(FONT, 40)
    body = ImageFont.truetype(FONT, 32)
    y = 60
    for i, line in enumerate(lines):
        draw.text((60, y), line, fill="black", font=title if i == 0 else body)
        y += 90
    return img


def main() -> None:
    out = ROOT / "data" / "input" / "sample.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    imgs = [render_page(p) for p in PAGES]
    imgs[0].save(out, save_all=True, append_images=imgs[1:], resolution=150.0)
    print("스캔형 PDF 저장:", out, f"({len(imgs)} 페이지)")


if __name__ == "__main__":
    main()

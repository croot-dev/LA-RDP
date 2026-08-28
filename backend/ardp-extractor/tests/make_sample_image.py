"""한글+영문 합성 이미지를 만들어 OCR 엔진 정확도를 빠르게 검증."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

LINES = [
    "안녕하세요 PaddleOCR 테스트입니다",
    "내부망 문서 OCR 파이프라인 2026",
    "Hello World 123 ABC test",
    "대한민국 서울특별시 영등포구",
]
FONT = r"C:\Windows\Fonts\malgun.ttf"


def make_image() -> np.ndarray:
    W, H = 900, 320
    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT, 34)
    y = 20
    for line in LINES:
        draw.text((30, y), line, fill="black", font=font)
        y += 70
    return np.array(img)[:, :, ::-1].copy()  # RGB -> BGR


def main() -> None:
    import cv2

    from pipeline.ocr import OcrEngine

    bgr = make_image()
    out = ROOT / "data" / "input" / "sample_synth.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), bgr)
    print("샘플 이미지 저장:", out)

    engine = OcrEngine()
    result = engine.run(bgr)
    print(f"\n검출/인식 줄 수: {len(result.lines)}")
    print("-" * 50)
    for line in result.lines:
        print(f"[{line.score:.3f}] {line.text}")
    print("-" * 50)
    print("\n기대 텍스트:")
    for line in LINES:
        print("  ", line)


if __name__ == "__main__":
    main()

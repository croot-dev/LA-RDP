"""텍스트 레이어 fast-path 단위테스트 (URD-OCR-001).

완료조건 검증:
  T1 text_layer_quality: 정상/빈문자/cid깨짐/치환문자 판정
  T2 PdfTextExtractor: born-digital PDF 페이지/영역 추출 + 좌표변환(상/하 영역 구분)
  T3 process(auto): 텍스트 레이어 사용(source=text_layer), OCR 엔진 미초기화
  T4 process(force): 텍스트 레이어 있어도 OCR 경로로 라우팅
  T5 process(off):  항상 텍스트 레이어 사용

OCR 모델/폰트 불필요 — 합성 born-digital PDF 와 Fake 엔진만 사용.
실행: uv run python tests/test_text_layer_fastpath.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, "src")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from pipeline.config import PipelineConfig                      # noqa: E402
from pipeline.docs.pdf import PdfTextExtractor, text_layer_quality  # noqa: E402
from pipeline.pipeline import DocumentPipeline                  # noqa: E402

TEXT = "Cleansor born-digital 12345"


def make_text_pdf(path: Path, text: str = TEXT, w: int = 300, h: int = 200) -> None:
    """표준 Helvetica 텍스트 레이어를 가진 최소 born-digital PDF 생성(의존성 없음)."""
    objs: list[bytes] = []
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objs.append(
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] "
        f"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>".encode()
    )
    stream = f"BT /F1 18 Tf 30 {h - 50} Td ({text}) Tj ET".encode()
    objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = b"%PDF-1.4\n"
    offsets: list[int] = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_pos = len(out)
    n = len(objs) + 1
    out += b"xref\n" + f"0 {n}\n".encode() + b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += b"trailer\n" + f"<< /Size {n} /Root 1 0 R >>\n".encode()
    out += b"startxref\n" + f"{xref_pos}\n".encode() + b"%%EOF"
    path.write_bytes(out)


class _FakeEngine:
    """OCR 엔진 스텁 — run() 호출 여부 확인용 (실모델 불필요)."""

    def __init__(self) -> None:
        self.calls = 0

    def run(self, image):
        self.calls += 1

        class _R:
            lines = []
            text = "OCR_FALLBACK"
        return _R()


def test_text_layer_quality() -> None:
    assert text_layer_quality("정상 한글 텍스트 1234", min_chars=5) is True
    assert text_layer_quality("", min_chars=5) is False
    assert text_layer_quality("   \n  ", min_chars=1) is False
    assert text_layer_quality("(cid:12)(cid:34)") is False          # ToUnicode 깨짐
    assert text_layer_quality("��� x") is False       # 치환문자 과다
    print("T1 OK: text_layer_quality")


def test_extractor(tmp: Path) -> None:
    pdf = tmp / "born.pdf"
    make_text_pdf(pdf)
    ex = PdfTextExtractor(pdf, dpi=200)
    try:
        assert len(ex) == 1
        assert "Cleansor" in ex.page_text(0)
        scale = 200 / 72.0
        w_px, h_px = int(300 * scale), int(200 * scale)
        # 텍스트는 PDF y=150(상단부) → 이미지 상반부에 위치
        top = ex.region_text(0, [0, 0, w_px, h_px // 2])
        bottom = ex.region_text(0, [0, h_px // 2, w_px, h_px])
        assert "Cleansor" in top, f"상단 영역에 텍스트 없음: {top!r}"
        assert "Cleansor" not in bottom, f"하단 영역에 잘못 추출: {bottom!r}"
    finally:
        ex.close()
    print("T2 OK: PdfTextExtractor 페이지/영역 추출 + 좌표변환")


def test_process_auto(tmp: Path) -> None:
    pdf = tmp / "born.pdf"
    make_text_pdf(pdf)
    pl = DocumentPipeline(PipelineConfig())          # ocr_mode=auto 기본
    doc = pl.process(pdf)
    assert {p.source for p in doc.pages} == {"text_layer"}
    assert "Cleansor" in doc.pages[0].text
    assert pl._engine is None, "auto fast-path 인데 OCR 엔진이 초기화됨"
    print("T3 OK: process(auto) 텍스트 레이어 사용 + 엔진 미초기화")


def test_process_force(tmp: Path) -> None:
    pdf = tmp / "born.pdf"
    make_text_pdf(pdf)
    cfg = PipelineConfig(); cfg.ocr_mode = "force"
    pl = DocumentPipeline(cfg)
    pl._engine = _FakeEngine()                        # 실모델 대신 스텁
    doc = pl.process(pdf)
    assert {p.source for p in doc.pages} == {"ocr"}, "force 인데 OCR 라우팅 안 됨"
    assert pl._engine.calls == 1
    print("T4 OK: process(force) OCR 라우팅")


def test_process_off(tmp: Path) -> None:
    pdf = tmp / "born.pdf"
    make_text_pdf(pdf)
    cfg = PipelineConfig(); cfg.ocr_mode = "off"
    pl = DocumentPipeline(cfg)
    pl._engine = _FakeEngine()
    doc = pl.process(pdf)
    assert {p.source for p in doc.pages} == {"text_layer"}
    assert pl._engine.calls == 0, "off 인데 OCR 호출됨"
    print("T5 OK: process(off) 텍스트 레이어 전용")


def _run_all() -> None:
    import tempfile
    test_text_layer_quality()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        test_extractor(tmp)
        test_process_auto(tmp)
        test_process_force(tmp)
        test_process_off(tmp)
    print("\nALL OK: text-layer fast-path (URD-OCR-001)")


if __name__ == "__main__":
    _run_all()

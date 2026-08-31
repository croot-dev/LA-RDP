"""parse() 출력 계약 통합 테스트.

샘플 PDF 를 임시 폴더로 파싱해 document.json/md, chunks.jsonl, validation.json,
assets/ 가 계약대로 생성되는지 검증한다. (레이아웃/표/OCR 모델 필요)

실행:
    uv run python tests/test_parse_contract.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "src")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from pipeline.pipeline import DocumentPipeline  # noqa: E402

SAMPLE = Path("data/input/2026022007343593K_02_01.pdf")
CHUNK_KEYS = {
    "chunk_id", "chunk_type", "document_id", "text", "unit_ids", "block_ids",
    "pages", "bbox_refs", "section_path", "char_count", "metadata",
}


def test_parse_contract() -> None:
    assert SAMPLE.is_file(), f"샘플 PDF 없음: {SAMPLE}"
    with tempfile.TemporaryDirectory() as tmp:
        out = DocumentPipeline().parse(SAMPLE, tmp)
        d = out.output_dir

        for name in ("document.json", "document.md", "chunks.jsonl", "validation.json"):
            assert (d / name).is_file(), f"누락: {name}"
        assert (d / "assets").is_dir(), "assets/ 디렉터리 누락"
        assets = list((d / "assets").glob("*.png"))
        assert assets, "asset PNG 가 하나도 없음"

        val = json.loads((d / "validation.json").read_text(encoding="utf-8"))
        assert val["valid"] is True, f"validation 실패: {val['errors']}"

        doc = json.loads((d / "document.json").read_text(encoding="utf-8"))
        tables = [
            b for p in doc["pages"] for b in p["blocks"] if b["block_type"] == "table"
        ]
        assert tables, "표 블록 없음"
        assert any(t["table"]["html"] for t in tables), "표 HTML 이 모두 비어있음"
        assert any(t["asset_path"] for t in tables), "표 asset_path 누락"

        lines = (d / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
        assert lines, "청크 없음"
        for line in lines:
            chunk = json.loads(line)
            assert CHUNK_KEYS.issubset(chunk), f"청크 키 누락: {CHUNK_KEYS - set(chunk)}"

    print("OK: parse 출력 계약 검증 통과")
    print(f"  metrics: {val['metrics']}")


if __name__ == "__main__":
    test_parse_contract()

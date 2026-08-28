"""XBRL DART 통합 회귀 테스트 — 실제 공시 대용량 fixture (선택적).

fixture(SK하이닉스 분기보고서 XBRL)가 없으면 SKIP 한다(다른 개발자/CI 재현성).
최소 합성 fixture 검증은 test_xbrl_unit.py 가 상시 수행.

실행:
    uv run python tests/test_xbrl_dart_integration.py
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
from pipeline.xbrl import is_xbrl_input  # noqa: E402

PKG = Path("data/input/[SK하이닉스]분기보고서_IFRS(원문XBRL)(2026.05.15)")
IFRS_CS_AXIS = (
    "{http://xbrl.ifrs.org/taxonomy/2021-03-24/ifrs-full}"
    "ConsolidatedAndSeparateFinancialStatementsAxis"
)
FACT_KEYS = {
    "concept_prefixed", "concept_expanded", "concept_local", "label_ko", "roles",
    "primary_statements", "context_ref", "period_type", "period_end",
    "explicit_dimensions", "typed_dimensions", "unit", "decimals", "precision",
    "nil", "value_raw", "value_numeric", "duplicate", "duplicate_count",
    "duplicate_conflict", "canonical", "source_file",
}


def test_xbrl_dart_integration() -> None:
    if not PKG.is_dir():
        print(f"SKIP: DART 통합 fixture 없음 ({PKG})")
        return

    assert is_xbrl_input(PKG)
    with tempfile.TemporaryDirectory() as tmp:
        out = DocumentPipeline().parse(PKG, tmp)
        d = out.output_dir

        for name in ("document.json", "document.md", "chunks.jsonl",
                     "validation.json", "xbrl_facts.jsonl", "xbrl_contexts.jsonl"):
            assert (d / name).is_file(), f"누락: {name}"

        val = json.loads((d / "validation.json").read_text(encoding="utf-8"))
        assert val["valid"] is True, val["errors"]
        assert val["xbrl"]["rendered_statement_count"] == 8

        doc = json.loads((d / "document.json").read_text(encoding="utf-8"))
        titles = [b["text"] for p in doc["pages"] for b in p["blocks"]
                  if b["block_type"] == "heading"]
        assert len(titles) == 8
        assert sum("연결" in t for t in titles) == 4
        assert sum("별도" in t for t in titles) == 4

        for p in doc["pages"]:
            title = next(b["text"] for b in p["blocks"]
                         if b["block_type"] == "heading")
            cols = next(b["table"]["columns"] for b in p["blocks"]
                        if b["block_type"] == "table")[1:]
            if "재무상태표" in title:
                assert all("~" not in c for c in cols), cols
            elif "손익" in title or "현금흐름" in title:
                assert all("~" in c for c in cols), (title, cols)

        facts = [json.loads(l) for l
                 in (d / "xbrl_facts.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(facts) > 4000
        assert FACT_KEYS.issubset(facts[0]), FACT_KEYS - set(facts[0])
        assert all(f["concept_expanded"].startswith("{") for f in facts[:50])

        assets = [f for f in facts if f["concept_prefixed"] == "ifrs-full:Assets"]
        assert any(f["label_ko"] == "자산" for f in assets)
        bs_assets = [
            f for f in assets
            if f["period_end"] == "2026-03-31"
            and list(f["explicit_dimensions"]) == [IFRS_CS_AXIS]
            and f["explicit_dimensions"][IFRS_CS_AXIS].endswith("ConsolidatedMember")
        ]
        assert bs_assets, "연결 자산총계 fact 미발견"
        assert bs_assets[0]["value_numeric"] == 222828744000000
        assert bs_assets[0]["unit"] == "KRW" and bs_assets[0]["decimals"] == "-6"
        assert any(f["unit"] == "KRW/shares" for f in facts), "EPS 단위 미보존"

    print("OK: XBRL DART 통합 검증 통과")
    print(f"  본문 {len(titles)}개 / facts {len(facts)} / xbrl {val['xbrl']}")


if __name__ == "__main__":
    test_xbrl_dart_integration()

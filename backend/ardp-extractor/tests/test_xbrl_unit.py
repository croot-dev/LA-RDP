"""XBRL 단위 테스트 — repo 동봉 합성 fixture(외부 의존 없음, CI 상시 실행).

검증: expanded QName 매칭 / statement type별 컬럼(instant) / 작은 statement 컬럼 유지
/ 라벨 / 원천 fact·context 산출 / 중복(count·conflict·canonical) / XBRL 검증 리포트
/ OCR 런타임 독립(파싱 중 OCR 엔진 미생성).

실행:
    uv run python tests/test_xbrl_unit.py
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

FIXTURE = Path(__file__).parent / "fixtures" / "xbrl_minimal"
CS_AXIS = (
    "{http://xbrl.ifrs.org/taxonomy/2021-03-24/ifrs-full}"
    "ConsolidatedAndSeparateFinancialStatementsAxis"
)


def test_xbrl_unit() -> None:
    assert FIXTURE.is_dir(), f"fixture 없음: {FIXTURE}"
    assert is_xbrl_input(FIXTURE)

    pipe = DocumentPipeline()
    with tempfile.TemporaryDirectory() as tmp:
        out = pipe.parse(FIXTURE, tmp)
        d = out.output_dir

        # OCR 런타임 독립: XBRL 파싱은 OCR 엔진을 만들지 않는다 (P0-1)
        assert pipe._engine is None, "XBRL 경로에서 OCR 엔진이 초기화됨"

        for name in ("document.json", "document.md", "chunks.jsonl",
                     "validation.json", "xbrl_facts.jsonl", "xbrl_contexts.jsonl",
                     "claims.jsonl", "evidence_links.jsonl", "entities.jsonl",
                     "manifest.json", "source_meta.normalized.json"):
            assert (d / name).is_file(), f"누락: {name}"

        val = json.loads((d / "validation.json").read_text(encoding="utf-8"))
        assert val["valid"] is True, val["errors"]

        # XBRL 전용 리포트 (P1-5)
        xr = val["xbrl"]
        assert xr["xbrl_valid"] is True, xr
        assert xr["primary_role_count"] == 1 and xr["rendered_statement_count"] == 1
        assert xr["unit_count"] == 1
        assert xr["unresolved_locator_count"] == 0
        assert xr["duplicate_fact_count"] >= 2          # Assets 쌍 + Equity 쌍
        assert xr["duplicate_conflict_count"] == 1       # Equity 700 vs 710

        doc = json.loads((d / "document.json").read_text(encoding="utf-8"))
        page = doc["pages"][0]
        title = next(b["text"] for b in page["blocks"] if b["block_type"] == "heading")
        assert "재무상태표" in title and "연결" in title
        table = next(b["table"] for b in page["blocks"] if b["block_type"] == "table")

        # statement type: 재무상태표 = instant 컬럼 (날짜형, '~' 없음)
        cols = table["columns"][1:]
        assert cols == ["2024.12.31", "2023.12.31", "2022.12.31"], cols  # 1-fact 컬럼 유지

        rows = {r[0].strip(): r[1:] for r in table["rows"]}
        assert rows["자산"] == ["1,000", "900", "800"], rows["자산"]
        assert "현금및현금성자산" in rows  # 라벨 fallback 동작

        # 진단: 선택/탈락 컨텍스트 기록 (P0-2)
        sel = page["diagnostics"]["context_selection"]
        assert len(sel["selected_contexts"]) == 3

        # ---- 원천 facts ----
        facts = [json.loads(l) for l
                 in (d / "xbrl_facts.jsonl").read_text(encoding="utf-8").splitlines()]
        # expanded QName 매칭 (P1-1)
        assert all({"concept_prefixed", "concept_expanded", "concept_local"}
                   <= set(f) for f in facts)
        assets = [f for f in facts if f["concept_prefixed"] == "ifrs-full:Assets"]
        a2024 = [f for f in assets if f["period_end"] == "2024-12-31"]
        assert a2024 and a2024[0]["value_numeric"] == 1000
        assert a2024[0]["concept_expanded"].startswith("{")
        # Assets@C2024 중복쌍 (비충돌)
        assert a2024[0]["duplicate_count"] == 2 and a2024[0]["duplicate_conflict"] is False
        # Equity 충돌 (P1-4)
        eq = [f for f in facts if f["concept_local"] == "Equity"]
        assert eq and all(f["duplicate_conflict"] for f in eq)
        assert sum(f["canonical"] for f in eq) == 1   # canonical 1개만

        # ---- 원천 contexts (P1-3) ----
        ctxs = [json.loads(l) for l
                in (d / "xbrl_contexts.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(ctxs) == 3
        c = next(c for c in ctxs if c["context_ref"] == "C2024")
        assert c["entity_identifier"] == "00000000"
        assert c["period_type"] == "instant" and c["period_end"] == "2024-12-31"
        assert c["explicit_dimensions"][CS_AXIS].endswith("ConsolidatedMember")

        # ---- claim 추적층 (Phase A) ----
        claims = [json.loads(l) for l
                  in (d / "claims.jsonl").read_text(encoding="utf-8").splitlines()]
        # 숫자형 canonical fact = Assets×3 + CurrentAssets×2 + Cash×2 + Equity(canonical)×1
        assert len(claims) == 8, len(claims)
        # source_meta 없음 → entity_id 는 XBRL 식별자 기반
        assert all(c["entity_id"] == "corp_00000000" for c in claims)
        a2024 = next(c for c in claims if c["predicate"] == "ifrs-full:Assets"
                     and c["period"]["end"] == "2024-12-31")
        # predicate 는 택소노미 연도 제거된 안정형 (시계열 매칭용)
        assert a2024["predicate"] == "ifrs-full:Assets"
        assert a2024["claim_group_label"] == \
            "corp_00000000|ifrs-full:Assets|2024-12-31|consolidated|KRW"
        assert a2024["claim_group_key"].startswith("sha256:")
        assert a2024["value_numeric"] == 1000
        assert a2024["period"]["fiscal"] == "2024Q4"   # 2024-12-31 = 연말(Q4)
        assert a2024["provenance"]["fact_id"] and a2024["status"] == "official"
        # claim_group_key 결정성: 같은 components → 같은 key
        from pipeline.claims import claim_group_key
        assert a2024["claim_group_key"] == claim_group_key(a2024["claim_group_components"])

        evidence = [json.loads(l) for l
                    in (d / "evidence_links.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(evidence) == len(claims)
        assert all(e["evidence_type"] == "xbrl_fact" for e in evidence)
        claim_ids = {c["claim_id"] for c in claims}
        assert all(e["claim_id"] in claim_ids for e in evidence)

        entities = [json.loads(l) for l
                    in (d / "entities.jsonl").read_text(encoding="utf-8").splitlines()]
        assert entities[0]["entity_id"] == "corp_00000000"
        assert entities[0]["external_ids"]["xbrl_identifier"] == "00000000"

    print("OK: XBRL 단위 테스트 통과 (합성 fixture)")


if __name__ == "__main__":
    test_xbrl_unit()

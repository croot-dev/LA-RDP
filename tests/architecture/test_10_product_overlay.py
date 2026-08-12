"""규칙 8 — **고객 오버레이가 «덮을 수 없는 것»을 코드가 집행한다.**

`product/` 와 `customer/` 는 오랫동안 README 와 빈 폴더로만 존재했다.
폴더는 규칙을 집행하지 않는다. 이 검사가 없으면 다음이 조용히 벌어진다.

  · 고객사 A 의 DataPack 봉투가 B 와 다르다        → 받는 쪽 해석이 깨진다
  · 고객사마다 임베딩 차원이 다르다                 → 벡터가 서로 무효다
  · 보안 등급 목록이 고객사마다 다르다              → 거버넌스 주장이 무너진다

그 순간 «하나의 제품»이 아니게 되고, 「AI 가 안심하고 소비하는 데이터」라는
주장은 고객사별 커스터마이징 이야기로 내려앉는다.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from ardp.autoconfigure.product import (
    IMMUTABLE_PATHS,
    OVERRIDABLE_PATHS,
    ProductDefinitionError,
    assert_overlay_is_allowed,
    load_product,
)

REPO = Path(__file__).resolve().parents[2]
PRODUCT = REPO / "product"
CUSTOMER = REPO / "customer"


def test_product_definition_exists_and_is_data_not_code() -> None:
    """제품 정의를 바꾸는 데 재배포가 필요하면 그것은 코드로 새어 나간 것이다."""
    assert (PRODUCT / "manifest.yaml").exists(), "product/manifest.yaml 이 없다"
    assert not list(PRODUCT.rglob("*.py")), "product/ 에 코드가 있다 — 여기는 데이터만 둔다"


def test_product_alone_is_a_complete_product() -> None:
    """오버레이가 하나도 없어도 «이것만으로 완전히 동작»해야 한다 (product/README 의 약속)."""
    definition = load_product(PRODUCT)
    assert definition.name and definition.version
    assert definition.envelope.get("sections"), "봉투 구획이 선언되지 않았다"
    assert definition.embedding.get("dimension"), "임베딩 계약이 없다"
    assert definition.governance.get("policy", {}).get("rules"), "기본 정책 규칙이 없다"


def test_immutable_and_overridable_do_not_overlap() -> None:
    top_level_immutable = {p.split(".")[0] for p in IMMUTABLE_PATHS}
    assert not (top_level_immutable & OVERRIDABLE_PATHS), (
        "같은 항목이 고정이면서 열려 있다 — 규칙이 둘로 갈렸다"
    )


@pytest.mark.parametrize(
    "overlay",
    [
        {"embedding": {"dimension": 768}},
        {"envelope": {"sections": ["data"]}},
        {"api": {"base_path": "/v2"}},
        {"storage": {"manifest_name": "other.json"}},
        {"security": {"classifications": ["mine"]}},
        {"lineage": {"required": False}},
        {"provenance": {"fields": []}},
    ],
)
def test_overlay_cannot_touch_immutable_paths(overlay: dict) -> None:
    """**경고가 아니라 부팅 실패다.** 경고는 언젠가 아무도 보지 않는다."""
    with pytest.raises(ProductDefinitionError):
        assert_overlay_is_allowed(overlay)


def test_overlay_cannot_invent_new_top_level_sections() -> None:
    """화이트리스트로 둔다 — 블랙리스트만 두면 새 항목이 «기본 허용»으로 샌다."""
    with pytest.raises(ProductDefinitionError):
        assert_overlay_is_allowed({"pipeline": {"steps": []}})


def test_overridable_overlay_is_accepted_and_merged() -> None:
    overlay_dir = CUSTOMER / "_example"
    assert (overlay_dir / "overlay.yaml").exists(), "예시 오버레이가 없다"
    overlay = yaml.safe_load((overlay_dir / "overlay.yaml").read_text(encoding="utf-8"))
    assert_overlay_is_allowed(overlay)

    merged = load_product(PRODUCT, CUSTOMER, "_example")
    base = load_product(PRODUCT)
    assert merged.terms != base.terms, "오버레이가 병합되지 않았다"
    assert merged.embedding == base.embedding, "고정 항목이 오버레이로 바뀌었다"
    assert merged.envelope == base.envelope, "봉투가 고객마다 달라졌다"


def test_schemas_are_json_schema_and_declare_the_envelope() -> None:
    """스키마를 JSON 으로 두는 이유: 다른 도구가 같은 파일을 그대로 먹어야 한다."""
    schemas = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (PRODUCT / "schemas").glob("*.json")}
    assert "datapack.schema" in schemas, "DataPack 스키마가 없다"
    required = set(schemas["datapack.schema"]["required"])
    assert {"provenance", "lineage", "execution", "sections"} <= required, (
        "DataPack 스키마가 계보·출처·실행기록을 «필수»로 두지 않았다 — "
        "선택이면 언젠가 비어서 나간다"
    )

    overlay_schema = schemas["customer-overlay.schema"]
    assert overlay_schema["additionalProperties"] is False
    assert set(overlay_schema["properties"]) <= OVERRIDABLE_PATHS, (
        "스키마가 코드보다 넓다 — 두 곳이 규칙을 다툰다"
    )

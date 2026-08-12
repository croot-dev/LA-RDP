"""제품 정의 + 고객 오버레이 — **README 의 철학을 코드로 집행한다.**

`product/` 는 ARDP 가 파는 것의 정의이고, `customer/<이름>/` 은 그 위의 오버레이다.
이전에는 이 구조가 폴더와 README 로만 있었다. 폴더는 규칙을 집행하지 않는다.

    ProductDefinition
            │
            ├── governance    기본 정책 · 등급 · 용어집
            ├── schemas       산출물 스키마 (버전 포함)
            ├── ui            화면 구성 · 기능 플래그
            └── envelope      DataPack 봉투 · 임베딩 · 계약   ← 고정
            │
            ▼
          merge  ◀───────── CustomerOverlay
            │
            ▼
        ARDP Engine

── 무엇이 고객에게 열려 있는가 ──────────────────────────────────────
열림   theme · navigation · terms · taxonomy · sources · prompts · features
고정   envelope · lineage · provenance · embedding · api · storage · security

**고정 항목은 «덮으면 실패한다».** 경고가 아니라 부팅 실패다. 경고로 두면
언젠가 아무도 안 보고, 그 순간 고객사마다 다른 DataPack 이 나간다.
그러면 「AI 가 안심하고 소비하는 데이터」라는 주장이 성립하지 않는다.

이 모듈이 `ardp-autoconfigure` 에 있는 이유: 설정 파일을 읽는 곳은 여기뿐이라는
규칙(test_02)이 이미 있고, 제품 정의도 «설정의 일종»이기 때문이다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

#: 고객이 «덮을 수 없는» 경로. 여기를 건드리는 오버레이는 부팅을 막는다.
IMMUTABLE_PATHS: frozenset[str] = frozenset(
    {
        "envelope",  # DataPack 봉투 구조
        "envelope.sections",
        "lineage",  # 계보 계약
        "provenance",  # 출처 계약
        "embedding",  # 임베딩 호환성
        "api",  # REST 계약
        "storage",  # 저장 스키마
        "security",  # 보안 불변식
        "schema_version",
    }
)

#: 고객이 덮을 수 있는 최상위 경로. 화이트리스트로 둔다 —
#: 블랙리스트만 두면 새 항목이 «기본 허용»으로 새어 나간다.
OVERRIDABLE_PATHS: frozenset[str] = frozenset(
    {"ui", "terms", "taxonomy", "sources", "prompts", "features", "governance"}
)

PRODUCT_MANIFEST = "manifest.yaml"


class ProductDefinitionError(RuntimeError):
    """제품 정의가 없거나, 고객 오버레이가 고정 항목을 덮으려 했다."""


@dataclass(frozen=True)
class ProductDefinition:
    """병합이 끝난 «최종» 제품 정의. 엔진은 이것만 본다."""

    name: str
    version: str
    customer: str = "_default"
    envelope: dict[str, Any] = field(default_factory=dict)
    embedding: dict[str, Any] = field(default_factory=dict)
    governance: dict[str, Any] = field(default_factory=dict)
    ui: dict[str, Any] = field(default_factory=dict)
    terms: dict[str, Any] = field(default_factory=dict)
    taxonomy: dict[str, Any] = field(default_factory=dict)
    sources: dict[str, Any] = field(default_factory=dict)
    prompts: dict[str, Any] = field(default_factory=dict)
    features: dict[str, Any] = field(default_factory=dict)
    schemas: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    def feature(self, name: str, default: bool = False) -> bool:
        return bool(self.features.get(name, default))

    def term(self, key: str) -> str:
        return str(self.terms.get(key, key))


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _read_tree(root: Path) -> dict[str, Any]:
    """폴더 하나를 «섹션 하나»로 읽는다. 파일명이 곧 키다.

    JSON Schema 는 `.json` 으로 둔다 — 다른 도구(프론트 검증기·문서 생성기)가
    같은 파일을 그대로 먹을 수 있어야 하기 때문이다.
    """
    out: dict[str, Any] = {}
    if not root.is_dir():
        return out
    for path in sorted(root.iterdir()):
        if path.suffix in (".yaml", ".yml"):
            out[path.stem] = _read_yaml(path)
        elif path.suffix == ".json":
            out[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return out


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def _paths_of(payload: dict[str, Any], prefix: str = "") -> set[str]:
    found: set[str] = set()
    for key, value in payload.items():
        path = f"{prefix}.{key}" if prefix else key
        found.add(path)
        if isinstance(value, dict):
            found |= _paths_of(value, path)
    return found


def assert_overlay_is_allowed(overlay: dict[str, Any]) -> None:
    """**집행 지점.** 고정 항목을 건드리면 여기서 부팅이 멈춘다."""
    touched = _paths_of(overlay)
    violations = sorted(
        p for p in touched if p in IMMUTABLE_PATHS or p.split(".")[0] in IMMUTABLE_PATHS
    )
    if violations:
        raise ProductDefinitionError(
            "고객 오버레이가 고정 항목을 덮으려 한다: "
            + ", ".join(violations)
            + "\n고정 항목은 DataPack 봉투 · 계보 · 임베딩 · API · 저장 · 보안이다. "
            "여기가 고객마다 달라지면 «AI 가 안심하고 소비하는 데이터»가 성립하지 않는다."
        )

    unknown = sorted(p for p in touched if "." not in p and p not in OVERRIDABLE_PATHS)
    if unknown:
        raise ProductDefinitionError(
            f"오버레이에 알 수 없는 최상위 항목: {unknown}. "
            f"덮을 수 있는 것은 {sorted(OVERRIDABLE_PATHS)} 뿐이다"
        )


def load_product(
    product_dir: Path | str,
    customer_dir: Path | str | None = None,
    customer: str = "_default",
) -> ProductDefinition:
    """제품 정의를 읽고 고객 오버레이를 병합한다.

    오버레이가 없어도 «제품만으로 완전히 동작»해야 한다 — product/README 의 약속이다.
    """
    root = Path(product_dir)
    manifest = _read_yaml(root / PRODUCT_MANIFEST)
    if not manifest:
        raise ProductDefinitionError(
            f"제품 정의가 없다: {root / PRODUCT_MANIFEST} — product/ 는 코드가 아니라 데이터다"
        )

    base: dict[str, Any] = dict(manifest)
    base.setdefault("governance", {}).update(_read_tree(root / "governance"))
    base.setdefault("ui", {}).update(_read_tree(root / "ui"))
    base["schemas"] = _read_tree(root / "schemas")

    merged = base
    if customer_dir is not None and customer not in ("", "_default"):
        overlay_root = Path(customer_dir) / customer
        overlay = dict(_read_yaml(overlay_root / "overlay.yaml"))
        overlay.setdefault("ui", {}).update(_read_tree(overlay_root / "ui"))
        overlay.setdefault("governance", {}).update(_read_tree(overlay_root / "governance"))
        overlay = {k: v for k, v in overlay.items() if v not in ({}, None)}
        assert_overlay_is_allowed(overlay)
        merged = _merge(base, overlay)

    section = lambda key: merged.get(key) or {}  # noqa: E731
    return ProductDefinition(
        name=str(merged.get("name", "ardp")),
        version=str(merged.get("version", "0")),
        customer=customer,
        envelope=section("envelope"),
        embedding=section("embedding"),
        governance=section("governance"),
        ui=section("ui"),
        terms=section("terms"),
        taxonomy=section("taxonomy"),
        sources=section("sources"),
        prompts=section("prompts"),
        features=section("features"),
        schemas=section("schemas"),
        raw=merged,
    )

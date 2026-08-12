"""packager.bundle — PackagerPort 의 한 구현. **AIReadyDataPack 을 봉인한다.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

── 이 파일이 ARDP 의 산출물을 정의한다 ─────────────────────────────
벡터 DB에 넣을 청크 묶음은 어느 파이프라인이나 만든다. 상품이 되는 지점은
소비하는 쪽이 다음에 답을 얻을 때다.

    어디서 왔어?        provenance   ← 커넥터가 만든 source_hash 가 뿌리
    무슨 처리 했어?      lineage      ← 입력 digest → 연산 → 출력 digest
    어떤 코드였어?      execution    ← engine_digest · operation_version
    어떤 모델이?        execution    ← model_version · prompt_version
    왜 이렇게 됐어?      governance   ← 판정 + 규칙 + 근거
    원본까지 갈 수 있어?  lineage 역방향 접기

── manifest 가 «목차»가 아니라 «봉인»인 이유 ────────────────────────
구획마다 digest 를 담는다. 그래서 팩을 받은 쪽이 우리에게 묻지 않고
「내가 받은 것이 만들어진 그것인가」를 혼자 확인할 수 있다.
목차만 있으면 팩은 신뢰의 대상이 아니라 «믿어 달라는 부탁»이 된다.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from ardp.autoconfigure import conditional_on_property
from ardp.core.contract import (
    DataPackManifest,
    ExecutionRecord,
    GovernanceRecord,
    LineageEdge,
    ProvenanceRecord,
    SemanticRecord,
    digest_of,
    to_dict,
)

SEVERITY = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}


@dataclass(frozen=True)
class PackedArtifact:
    """봉인된 팩. 파이프라인은 이것을 오브젝트 스토리지에 내려놓기만 한다."""

    pack_id: str
    body: bytes
    record_count: int
    manifest: DataPackManifest


class BundlePackager:
    name = "bundle"

    def __init__(self, pretty: bool, publish_prefix: str) -> None:
        self._pretty = pretty
        self._prefix = publish_prefix
        self._object: Any = None

    def bind(self, context: Any) -> None:
        """발행 대상 저장소는 «전부 조립된 뒤» 받는다 (2단계 조립)."""
        self._object = context.beans.get("object")

    # ── 봉인 ─────────────────────────────────────────────────────────
    def pack(self, spec: dict[str, Any]) -> PackedArtifact:
        request = spec["request"]
        product = spec.get("product")
        sections: dict[str, list[dict[str, Any]]] = spec.get("sections", {})
        operations = list(spec.get("operations", []))

        pack_id = f"pack-{uuid.uuid4().hex[:16]}"
        body_sections = {
            "data": {
                "chunks": sections.get("chunks", []),
                "embeddings": sections.get("embeddings", []),
            },
            "semantic": to_dict(_semantic_of(sections, product)),
            "governance": to_dict(_governance_of(sections, product)),
            "provenance": [to_dict(p) for p in _provenance_of(sections)],
            "lineage": [to_dict(e) for e in _lineage_of(operations)],
            "execution": [to_dict(e) for e in _execution_of(operations)],
        }

        manifest = DataPackManifest(
            pack_id=pack_id,
            product=getattr(product, "name", "ardp"),
            product_version=str(getattr(product, "version", "0")),
            customer=str(getattr(product, "customer", "_default")),
            run_id=request.run_id,
            partition=request.partition,
            created_at=datetime.now(UTC).isoformat(timespec="seconds"),
            embedding=dict(spec.get("embedding", {})),
            sections={name: _digest(value) for name, value in body_sections.items()},
            artifacts=tuple(request.inputs),
            provenance=_provenance_of(sections),
            semantic=_semantic_of(sections, product),
            governance=_governance_of(sections, product),
            lineage=_lineage_of(operations),
            execution=_execution_of(operations),
            schema_version=str(getattr(product, "envelope", {}).get("version", "1")),
        )

        document = {"manifest": to_dict(manifest), **body_sections}
        body = json.dumps(
            document,
            ensure_ascii=False,
            sort_keys=True,
            indent=2 if self._pretty else None,
        ).encode("utf-8")

        return PackedArtifact(
            pack_id=pack_id,
            body=body,
            record_count=len(sections.get("chunks", [])),
            manifest=manifest,
        )

    # ── 발행 ─────────────────────────────────────────────────────────
    def publish(self, ref: Any) -> str:
        """«찾을 수 있게» 만든다. 팩을 복사하지 않는다 — 포인터만 남긴다.

        복사하면 같은 데이터가 두 곳에 생기고, 그 순간 어느 쪽이 진짜인지에 대한
        질문이 생긴다. digest 가 있으므로 포인터로 충분하다.
        """
        pointer = json.dumps(to_dict(ref), ensure_ascii=False, indent=2).encode("utf-8")
        key = f"{self._prefix}/{ref.run_id}/{ref.short_digest}.json"
        if self._object is None:
            raise PackagerNotBound(
                "발행 대상 저장소가 연결되지 않았다 — bind(context) 가 호출되지 않았다"
            )
        return self._object.put_bytes(key, pointer)


class PackagerNotBound(RuntimeError):
    """2단계 조립이 끝나기 전에 발행을 시도했다."""


# ── 구획 만들기 ───────────────────────────────────────────────────────
def _digest(value: Any) -> str:
    return digest_of(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8"))


def _provenance_of(sections: dict[str, list[dict[str, Any]]]) -> tuple[ProvenanceRecord, ...]:
    return tuple(
        ProvenanceRecord(
            source_id=str(d.get("source_id", "")),
            source_uri=str(d.get("source_uri", "")),
            source_hash=str(d.get("source_hash", "")),
            collected_at=str(d.get("collected_at", "")),
            producer=str(d.get("producer", "")),
            media_type=str(d.get("media_type", "")),
            byte_size=int(d.get("byte_size", 0)),
            labels=dict(d.get("labels", {})),
        )
        for d in sections.get("documents", [])
    )


def _semantic_of(sections: dict[str, list[dict[str, Any]]], product: Any) -> SemanticRecord:
    return SemanticRecord(
        entities=tuple(sections.get("semantics", [])),
        relations=tuple(sections.get("relations", [])),
        taxonomy=tuple(getattr(product, "taxonomy", {}).get("nodes", [])),
        ontology_version=str(getattr(product, "version", "0")),
    )


def _governance_of(sections: dict[str, list[dict[str, Any]]], product: Any) -> GovernanceRecord:
    """팩 전체의 등급은 **가장 강한 판정**을 따른다. 평균이나 다수결이 아니다."""
    decisions = sections.get("decisions", [])
    policy = (getattr(product, "governance", {}) or {}).get("policy", {})
    strongest = "public"
    for decision in decisions:
        candidate = str(decision.get("classification", "internal"))
        if SEVERITY.get(candidate, 1) > SEVERITY.get(strongest, 0):
            strongest = candidate
    return GovernanceRecord(
        classification=(
            strongest
            if decisions
            else str(policy.get("default", {}).get("classification", "internal"))
        ),
        policy_version=str(policy.get("version", "0")),
        decisions=tuple(decisions),
        approvals=(),
        usage=dict(policy.get("usage", {})),
    )


def _lineage_of(operations: list[Any]) -> tuple[LineageEdge, ...]:
    return tuple(
        LineageEdge(
            operation_id=op.operation_id,
            step=op.step,
            input_digests=tuple(i.digest for i in op.inputs),
            output_digests=tuple(o.digest for o in op.outputs),
        )
        for op in operations
    )


def _execution_of(operations: list[Any]) -> tuple[ExecutionRecord, ...]:
    return tuple(
        ExecutionRecord(
            operation_id=op.operation_id,
            step=op.step,
            operation_version=op.operation_version,
            engine_digest=op.engine_digest,
            started_at=op.started_at,
            ended_at=op.ended_at,
            parameters=dict(op.parameters),
            model_version=op.model_version,
            prompt_version=op.prompt_version,
        )
        for op in operations
    )


@conditional_on_property("components.packager.binding", having_value="bundle")
def autoconfigure(props: dict[str, Any]) -> BundlePackager:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    return BundlePackager(
        pretty=bool(props.get("pretty", True)),
        publish_prefix=str(props.get("publish_prefix", "datapacks")),
    )

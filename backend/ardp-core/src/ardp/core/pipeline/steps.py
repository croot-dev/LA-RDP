"""단계 구현 — **워크플로우 엔진이 있든 없든 «이 코드»가 돈다.**

각 단계의 모양은 예외 없이 같다.

    StepRequest ─▶ 입력 아티팩트 읽기 ─▶ 포트 호출 ─▶ 출력 아티팩트 쓰기 ─▶ StepManifest

모양이 같아야 러너가 단계를 «몰라도» 된다. inprocess 든 K8s Job 이든
`submit(request)` 하나로 끝나는 것은 여기가 균일하기 때문이다.

단계는 포트만 부른다. 구현(pgvector·onnx·s3…)을 여기서 import 하면
`ardp-core` 가 인프라를 알게 되고 test_01 이 막는다.

── 포트 경계를 건너는 값은 «항상 평범한 dict» 다 ────────────────────
포트가 dataclass 를 돌려주는 것은 «만드는 쪽»의 편의다. 그 값이 다른 포트로
넘어갈 때는 JSONL 을 거쳐 온 것과 «같은 모양»이어야 한다. 그렇지 않으면
한 프로세스에서 이어 돌릴 때와 파드를 나눠 돌릴 때 코드 경로가 갈리고,
갈린 경로는 언젠가 한쪽에서만 깨진다. 그래서 저장소에 넘기기 직전 `to_dict` 로 낮춘다.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from ardp.core.contract.artifact import ArtifactKind
from ardp.core.contract.codec import to_dict
from ardp.core.contract.step import (
    OperationManifest,
    StepManifest,
    StepName,
    StepRequest,
    StepStatus,
)
from ardp.core.pipeline.artifacts import ArtifactStore, utc_now

#: 단계별 «입력의 출처». 계보의 골격이자 재실행 계획의 근거다.
#: (생산 단계, 아티팩트 종류) — 이 표가 곧 파이프라인의 의존 그래프다.
STEP_INPUTS: dict[StepName, tuple[tuple[StepName, str], ...]] = {
    StepName.COLLECT: (),
    StepName.PARSE: ((StepName.COLLECT, ArtifactKind.DOCUMENTS.value),),
    StepName.CHUNK: ((StepName.PARSE, ArtifactKind.PARSED.value),),
    StepName.EMBED: ((StepName.CHUNK, ArtifactKind.CHUNKS.value),),
    StepName.ANALYZE_SEMANTICS: ((StepName.CHUNK, ArtifactKind.CHUNKS.value),),
    StepName.ANALYZE_RELATIONS: (
        (StepName.CHUNK, ArtifactKind.CHUNKS.value),
        (StepName.ANALYZE_SEMANTICS, ArtifactKind.SEMANTICS.value),
    ),
    StepName.GOVERN: (
        (StepName.CHUNK, ArtifactKind.CHUNKS.value),
        (StepName.ANALYZE_SEMANTICS, ArtifactKind.SEMANTICS.value),
    ),
    StepName.PACKAGE: (
        (StepName.COLLECT, ArtifactKind.DOCUMENTS.value),
        (StepName.CHUNK, ArtifactKind.CHUNKS.value),
        (StepName.EMBED, ArtifactKind.EMBEDDINGS.value),
        (StepName.ANALYZE_SEMANTICS, ArtifactKind.SEMANTICS.value),
        (StepName.ANALYZE_RELATIONS, ArtifactKind.RELATIONS.value),
        (StepName.GOVERN, ArtifactKind.DECISIONS.value),
    ),
    StepName.PUBLISH: ((StepName.PACKAGE, ArtifactKind.DATAPACK.value),),
}


class StepExecution:
    """단계 하나의 실행 문맥. 시작·끝 시각과 연산 신원을 한 곳에서 만든다."""

    def __init__(self, ctx: Any, request: StepRequest) -> None:
        self.ctx = ctx
        self.request = request
        self.store = ArtifactStore(ctx.get("object"))
        self.operation_id = f"op-{uuid.uuid4().hex[:12]}"
        self.started_at = utc_now()
        self.model_version: str | None = None
        self.prompt_version: str | None = None

    # ── 입력 ───────────────────────────────────────────────────────
    def read(self, kind: str) -> list[dict[str, Any]]:
        return self.store.read(self.request.input_of(kind))

    def read_optional(self, kind: str) -> list[dict[str, Any]]:
        try:
            ref = self.request.input_of(kind)
        except KeyError:
            return []
        return self.store.read(ref)

    # ── 출력 ───────────────────────────────────────────────────────
    def emit(self, kind: str, records: list[Any], **labels: str):
        return self.store.write(
            run_id=self.request.run_id,
            partition=self.request.partition,
            step=self.request.step,
            kind=kind,
            records=records,
            labels=labels,
        )

    def finish(self, *outputs, message: str = "") -> StepManifest:
        operation = OperationManifest(
            operation_id=self.operation_id,
            step=self.request.step,
            operation_version=self.request.operation_version,
            engine_digest=str(self.ctx.env.get("app.engine_digest", "unset")),
            started_at=self.started_at,
            ended_at=utc_now(),
            inputs=tuple(self.request.inputs),
            outputs=tuple(outputs),
            parameters=dict(self.request.parameters),
            model_version=self.model_version,
            prompt_version=self.prompt_version,
        )
        manifest = StepManifest(
            external_id=f"{self.request.run_id}:{self.request.step}",
            run_id=self.request.run_id,
            step=self.request.step,
            status=StepStatus.SUCCEEDED.value,
            partition=self.request.partition,
            outputs=tuple(outputs),
            operation=operation,
            message=message,
        )
        self.store.put_manifest(manifest)
        return manifest


# ══════════════════════════════════════════════════════════════════════
# 단계들
# ══════════════════════════════════════════════════════════════════════
def sources_of(request: StepRequest) -> list[str] | None:
    """파티션의 «원천 축»을 수집 범위로 쓴다.

    파티션이 `날짜|원천` 인데 수집이 전량을 훑으면 파티션은 이름표일 뿐이다.
    "어제, LIG 원천만 다시" 가 한 번의 백필이 되려면 여기서 좁혀야 한다.
    명시적 파라미터가 있으면 그것이 이긴다 — 수동 재실행의 여지를 남긴다.
    """
    explicit = request.parameters.get("sources")
    if explicit:
        return list(explicit)
    if request.partition and "|" in request.partition:
        return [request.partition.split("|", 1)[1]]
    return None


def step_collect(ctx: Any, request: StepRequest) -> StepManifest:
    """Connector — 원천에서 받아 온다. **파이프라인이 만들지 않은 유일한 사실.**"""
    ex = StepExecution(ctx, request)
    connector = ctx.get("connector")
    documents = connector.ingest(sources_of(request))
    ref = ex.emit(ArtifactKind.DOCUMENTS.value, documents, producer=connector.name)
    return ex.finish(ref, message=f"{connector.name}: {ref.record_count}건 수집")


def step_parse(ctx: Any, request: StepRequest) -> StepManifest:
    """Doc Processing — 원문 → 구조. 내용은 아직 보존된다."""
    ex = StepExecution(ctx, request)
    extractor = ctx.get("extractor")
    parsed = [extractor.parse(d) for d in ex.read(ArtifactKind.DOCUMENTS.value)]
    return ex.finish(ex.emit(ArtifactKind.PARSED.value, parsed))


def step_chunk(ctx: Any, request: StepRequest) -> StepManifest:
    """Feature Processing — 검색·임베딩 단위로 자른다."""
    ex = StepExecution(ctx, request)
    extractor = ctx.get("extractor")
    chunks: list[Any] = []
    for parsed in ex.read(ArtifactKind.PARSED.value):
        chunks.extend(extractor.chunk(parsed))
    return ex.finish(ex.emit(ArtifactKind.CHUNKS.value, chunks))


def step_embed(ctx: Any, request: StepRequest) -> StepManifest:
    """가장 비싼 단계. 벡터 저장소 반영까지 여기서 끝낸다."""
    ex = StepExecution(ctx, request)
    extractor = ctx.get("extractor")
    chunks = ex.read(ArtifactKind.CHUNKS.value)
    embeddings = extractor.embed(chunks)
    ex.model_version = getattr(extractor, "model_version", extractor.name)

    vector_store = ctx.get("vector")
    _assert_embedding_contract(extractor, vector_store)
    vector_store.upsert([to_dict(e) for e in embeddings])

    ref = ex.emit(
        ArtifactKind.EMBEDDINGS.value,
        embeddings,
        dimension=str(extractor.dimension),
        model=ex.model_version,
    )
    return ex.finish(ref)


def step_analyze_semantics(ctx: Any, request: StepRequest) -> StepManifest:
    """Domain Agent — 엔티티·의미. 관계와 «따로» 재시도되어야 하므로 분리한다."""
    ex = StepExecution(ctx, request)
    agent = ctx.get("domain_agent")
    ex.model_version, ex.prompt_version = agent.model_version, agent.prompt_version
    entities = agent.analyze_semantics(ex.read(ArtifactKind.CHUNKS.value))
    return ex.finish(ex.emit(ArtifactKind.SEMANTICS.value, entities))


def step_analyze_relations(ctx: Any, request: StepRequest) -> StepManifest:
    """관계. 그래프 저장소 반영까지 여기서 끝낸다."""
    ex = StepExecution(ctx, request)
    agent = ctx.get("domain_agent")
    ex.model_version, ex.prompt_version = agent.model_version, agent.prompt_version
    relations = agent.analyze_relations(
        ex.read(ArtifactKind.CHUNKS.value), ex.read(ArtifactKind.SEMANTICS.value)
    )
    ctx.get("graph").put_edges([to_dict(r) for r in relations])
    return ex.finish(ex.emit(ArtifactKind.RELATIONS.value, relations))


def step_govern(ctx: Any, request: StepRequest) -> StepManifest:
    """Governance Manager — **판정과 근거를 같이 낸다.** 근거 없는 판정은 감사에 못 쓴다."""
    ex = StepExecution(ctx, request)
    governance = ctx.get("governance")
    governance.load_bundle()
    subjects = ex.read(ArtifactKind.CHUNKS.value) + ex.read(ArtifactKind.SEMANTICS.value)
    decisions = [governance.decide(s) for s in subjects]
    ref = ex.emit(ArtifactKind.DECISIONS.value, decisions, policy_version=governance.policy_version)
    return ex.finish(ref)


def step_package(ctx: Any, request: StepRequest) -> StepManifest:
    """Data Packager — **AIReadyDataPack 을 봉인한다.**

    이 단계가 ARDP 의 산출물이다. 데이터만 모으는 것이 아니라
    provenance · lineage · execution · governance 를 «같이» 넣는다.
    나중에 붙이는 계보는 계보가 아니기 때문이다.
    """
    ex = StepExecution(ctx, request)
    packager = ctx.get("packager")
    pack = packager.pack(
        {
            "request": request,
            "product": ctx.product,
            "sections": {kind: ex.read_optional(kind) for kind in _PACK_SECTIONS},
            "operations": _operations_of(ex.store, request),
            "embedding": ctx.get("extractor").embedding_contract,
        }
    )
    ref = ex.store.write_blob(
        run_id=request.run_id,
        partition=request.partition,
        step=request.step,
        kind=ArtifactKind.DATAPACK.value,
        name="datapack.json",
        body=pack.body,
        media_type="application/json",
        record_count=pack.record_count,
    )
    return ex.finish(ref, message=f"datapack {pack.pack_id}")


def step_publish(ctx: Any, request: StepRequest) -> StepManifest:
    """Dataset Publisher — 팩을 «찾을 수 있게» 만든다."""
    ex = StepExecution(ctx, request)
    ref = request.input_of(ArtifactKind.DATAPACK.value)
    uri = ctx.get("packager").publish(ref)

    # 카탈로그 행에 등급을 «같이» 넣는다. 목록 화면이 팩을 열지 않고도
    # 「이건 대외비」를 말할 수 있어야 하기 때문이다.
    manifest = json.loads(ex.store.read_raw(ref).decode("utf-8"))["manifest"]
    ctx.get("relational").put(
        "datapack",
        [
            {
                "run_id": request.run_id,
                "partition": request.partition,
                "pack_id": manifest.get("pack_id", ""),
                "uri": uri,
                "artifact_uri": ref.uri,
                "digest": ref.digest,
                "record_count": ref.record_count,
                "classification": _governance(manifest).get("classification", "internal"),
                "policy_version": _governance(manifest).get("policy_version", "0"),
                "published_at": utc_now(),
            }
        ],
    )
    return ex.finish(ref, message=uri)


_PACK_SECTIONS = (
    ArtifactKind.DOCUMENTS.value,
    ArtifactKind.CHUNKS.value,
    ArtifactKind.EMBEDDINGS.value,
    ArtifactKind.SEMANTICS.value,
    ArtifactKind.RELATIONS.value,
    ArtifactKind.DECISIONS.value,
)


def _governance(manifest: dict[str, Any]) -> dict[str, Any]:
    return manifest.get("governance") or {}


def _operations_of(store: ArtifactStore, request: StepRequest) -> list[OperationManifest]:
    """이 실행에서 이미 끝난 단계들의 연산 기록. **lineage 구획의 원재료.**"""
    found: list[OperationManifest] = []
    for name in StepName.sequence():
        if name is StepName.PACKAGE:
            break
        manifest = store.get_manifest(request.run_id, request.partition, name.value)
        if manifest and manifest.operation:
            found.append(manifest.operation)
    return found


def _assert_embedding_contract(extractor: Any, vector_store: Any) -> None:
    """차원이 어긋난 채로 upsert 하면 «조용히» 검색 품질만 나빠진다."""
    if vector_store.dimension and vector_store.dimension != extractor.dimension:
        raise EmbeddingContractViolation(
            f"임베딩 계약 위반 — 추출기 {extractor.dimension} 차원, "
            f"벡터 저장소 {vector_store.dimension} 차원. 기존 벡터는 무효다"
        )


class EmbeddingContractViolation(RuntimeError):
    """선언된 임베딩 계약과 실제가 다르다."""


#: StepName → 구현. **이 표가 없으면 단계 이름이 다시 흩어진다.**
HANDLERS = {
    StepName.COLLECT: step_collect,
    StepName.PARSE: step_parse,
    StepName.CHUNK: step_chunk,
    StepName.EMBED: step_embed,
    StepName.ANALYZE_SEMANTICS: step_analyze_semantics,
    StepName.ANALYZE_RELATIONS: step_analyze_relations,
    StepName.GOVERN: step_govern,
    StepName.PACKAGE: step_package,
    StepName.PUBLISH: step_publish,
}

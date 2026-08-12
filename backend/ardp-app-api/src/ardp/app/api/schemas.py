"""REST 응답 모델 — **contracts/openapi.json 의 진실.**

프론트가 보는 타입은 여기서 «생성»된다. 손으로 두 번 적지 않는다.

    응답 모델 ──[make codegen]──▶ contracts/openapi.json ──▶ api-client/schema.d.ts

그래서 이 파일을 고치고 codegen 을 돌리지 않으면 CI 가 계약 드리프트로 실패한다.

── 왜 core 의 dataclass 를 그대로 노출하지 않는가 ──────────────────
`ardp.core.contract` 는 «엔진 내부의 계약»이고 이것은 «외부에 약속한 계약»이다.
둘을 같은 클래스로 두면 내부 리팩터가 곧 API 파괴가 된다. 모양이 겹치는 것은
지금 우연이고, 그 우연에 기대면 나중에 둘 다 못 바꾼다.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Health(BaseModel):
    status: str = Field(examples=["ok"])
    profile: str
    product: str
    product_version: str
    customer: str
    engine_digest: str
    components: dict[str, str] = Field(description="컴포넌트 → 조립된 구현")
    observability: bool = Field(
        default=False,
        description="트레이스가 «실제로» 내보내지는가. 켠 줄 알았는데 안 켜진 상태를 구분한다.",
    )


class ProductView(BaseModel):
    """화면 구성의 «데이터». 메뉴 하나 바꾸려고 프론트를 다시 빌드하지 않는다."""

    name: str
    version: str
    customer: str
    ui: dict = Field(default_factory=dict)
    terms: dict[str, str] = Field(default_factory=dict)
    taxonomy: dict = Field(default_factory=dict)
    features: dict[str, bool] = Field(default_factory=dict)


class SourceView(BaseModel):
    id: str
    label: str


class ArtifactView(BaseModel):
    kind: str
    uri: str
    digest: str
    record_count: int
    produced_by: str
    produced_at: str


class StepView(BaseModel):
    step: str
    status: str
    record_count: int
    message: str = ""
    outputs: list[ArtifactView] = Field(default_factory=list)


class RunRequest(BaseModel):
    partition: str | None = Field(default=None, description="날짜|원천")
    sources: list[str] | None = None


class RunView(BaseModel):
    run_id: str
    partition: str | None = None
    steps: list[StepView] = Field(default_factory=list)
    datapack_uri: str | None = None


class DataPackView(BaseModel):
    """목록 한 줄.

    `uri` 는 **팩 자체**를 가리킨다 — 이것이 `/lineage` 에 그대로 들어간다.
    `published_uri` 는 카탈로그 포인터이며 «찾기» 용이다. 둘을 하나로 합치면
    목록에서 계보로 넘어갈 때 한쪽이 다른 쪽을 가리키지 못한다.
    """

    pack_id: str
    run_id: str
    partition: str | None = None
    created_at: str
    classification: str
    policy_version: str = "0"
    record_count: int
    uri: str
    published_uri: str


class ProvenanceView(BaseModel):
    source_id: str
    source_uri: str
    source_hash: str
    collected_at: str
    producer: str


class LineageEdgeView(BaseModel):
    operation_id: str
    step: str
    input_digests: list[str] = Field(default_factory=list)
    output_digests: list[str] = Field(default_factory=list)


class ExecutionView(BaseModel):
    operation_id: str
    step: str
    operation_version: str
    engine_digest: str
    model_version: str | None = None
    prompt_version: str | None = None


class LineageView(BaseModel):
    """**「원본까지 돌아갈 수 있어?」의 REST 판.**"""

    pack_id: str
    classification: str
    policy_version: str
    provenance: list[ProvenanceView] = Field(default_factory=list)
    lineage: list[LineageEdgeView] = Field(default_factory=list)
    execution: list[ExecutionView] = Field(default_factory=list)


class SearchRequest(BaseModel):
    query: str
    limit: int = 10


class SearchHit(BaseModel):
    chunk_id: str
    score: float


class SearchResponse(BaseModel):
    hits: list[SearchHit] = Field(default_factory=list)
    dimension: int

"""REST 표면 — **프론트가 보는 유일한 백엔드.**

BFF 가 여기로만 온다. 프론트는 워크플로우 엔진의 GraphQL 도, 저장소도 직접 부르지
않는다 (test_05 가 막는다). 그래서 엔진을 바꿔도 화면이 그대로다.

── 부팅이 «지연»인 이유 ────────────────────────────────────────────
`tools/export_openapi.py` 는 스키마만 필요하다. import 시점에 조립하면
계약을 뽑는 데 DB·모델 게이트웨이가 필요해지고, 그러면 CI 의 codegen 검사가
인프라를 요구하게 된다. 계약은 인프라 없이 뽑혀야 한다.
"""

from __future__ import annotations

import json
from typing import Any

from ardp.app.api.schemas import (
    ArtifactView,
    DataPackView,
    ExecutionView,
    Health,
    LineageEdgeView,
    LineageView,
    ProductView,
    ProvenanceView,
    RunRequest,
    RunView,
    SearchRequest,
    SearchResponse,
    SourceView,
    StepView,
)
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import RedirectResponse, Response

API_PREFIX = "/api/v1"


class Engine:
    """컨텍스트를 «한 번만» 조립하고 라우트에 나눠 준다."""

    def __init__(self, ctx: Any = None) -> None:
        self._ctx = ctx

    def __call__(self) -> Any:
        if self._ctx is None:
            from ardp.autoconfigure import bootstrap

            self._ctx = bootstrap()
        return self._ctx


def _instrument(app: FastAPI, ctx: Any) -> None:
    """HTTP 요청을 트레이스의 «뿌리»로 만든다.

    이것이 없으면 `POST /runs` 로 시작한 실행의 스팬이 부모 없이 떠 있고,
    「어느 요청이 이 파이프라인을 돌렸나」를 시각으로 맞춰야 한다.
    붙이면 HTTP → pipeline.run → step → artifact 가 한 트레이스로 이어진다.

    계측 패키지가 없으면 «조용히» 넘어간다 — 관측은 선택이고,
    안 깔았다고 API 가 안 뜨는 것은 과하다. 켰는지 여부는 /health 가 말한다.
    """
    if not getattr(ctx, "observability", False):
        return
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    except ImportError:
        return
    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,docs,openapi.json,favicon.ico")


def create_app(ctx: Any = None) -> FastAPI:
    engine = Engine(ctx)
    app = FastAPI(
        title="ARDP Platform API",
        version="1",
        description="AI Ready Data Platform — 산출물과 그 계보를 돌려주는 유일한 표면",
        openapi_url=f"{API_PREFIX}/openapi.json",
    )

    # ── 운영자 편의 — **계약이 아니다** ───────────────────────────
    # include_in_schema=False 로 두어 contracts/openapi.json 에 들어가지 않게 한다.
    # 여기 있는 것은 «사람이 브라우저로 열었을 때»를 위한 것이고, 프론트가 소비하는
    # 계약이 아니다. 계약에 섞이면 편의를 하나 추가할 때마다 프론트 코드가 재생성된다.
    @app.get("/", include_in_schema=False)
    def index() -> RedirectResponse:
        """루트에서 맨 404 를 보여주지 않는다.

        API 서버의 첫인상이 404 이면 «포트가 틀렸나 / 서버가 죽었나 / 경로가 틀렸나»를
        구분할 수 없다. 셋 다 똑같이 404 로 보이기 때문이다. 문서로 보내면
        그 세 질문이 한 번에 답해진다 — 화면이 뜨면 서버는 살아 있고 포트도 맞다.
        """
        return RedirectResponse(url="/docs")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        """브라우저가 반드시 한 번 묻는다. 로그에 404 를 남기지 않는다."""
        return Response(status_code=204)

    @app.get(f"{API_PREFIX}/health", response_model=Health, tags=["system"])
    def health(ctx=Depends(engine)) -> Health:
        return Health(
            status="ok",
            profile=ctx.env.profile,
            product=ctx.product.name,
            product_version=ctx.product.version,
            customer=ctx.product.customer,
            engine_digest=str(ctx.env.get("app.engine_digest", "unset")),
            components={name: bean.name for name, bean in ctx.beans.items()},
            observability=bool(getattr(ctx, "observability", False)),
        )

    @app.get(f"{API_PREFIX}/product", response_model=ProductView, tags=["product"])
    def product(ctx=Depends(engine)) -> ProductView:
        """화면 구성은 «데이터»다. 고객 오버레이가 이미 병합된 상태로 나간다."""
        definition = ctx.product
        return ProductView(
            name=definition.name,
            version=definition.version,
            customer=definition.customer,
            ui=definition.ui,
            terms=definition.terms,
            taxonomy=definition.taxonomy,
            features=definition.features,
        )

    @app.get(f"{API_PREFIX}/sources", response_model=list[SourceView], tags=["sources"])
    def sources(ctx=Depends(engine)) -> list[SourceView]:
        labels = {k: v.get("label", k) for k, v in (ctx.product.sources or {}).items()}
        return [
            SourceView(id=name, label=labels.get(name, name))
            for name in ctx.get("runner").list_sources()
        ]

    @app.post(f"{API_PREFIX}/runs", response_model=RunView, tags=["runs"], status_code=202)
    def start_run(payload: RunRequest, ctx=Depends(engine)) -> RunView:
        """파이프라인 1회. **오케스트레이터가 없어도 돈다** — 러너가 계약이기 때문이다."""
        from ardp.core.pipeline import run as run_pipeline

        result = run_pipeline(
            ctx,
            partition=payload.partition,
            parameters={"sources": payload.sources} if payload.sources else None,
        )
        return _run_view(result.run_id, result.partition, result.manifests, result.datapack_uri)

    @app.get(f"{API_PREFIX}/runs/{{run_id}}", response_model=RunView, tags=["runs"])
    def get_run(run_id: str, partition: str | None = None, ctx=Depends(engine)) -> RunView:
        from ardp.core.contract import StepName
        from ardp.core.pipeline.artifacts import ArtifactStore

        store = ArtifactStore(ctx.get("object"))
        manifests = [
            m
            for m in (store.get_manifest(run_id, partition, s.value) for s in StepName.sequence())
            if m is not None
        ]
        if not manifests:
            raise HTTPException(status_code=404, detail=f"실행을 찾지 못했다: {run_id}")
        published = next((m for m in manifests if m.step == StepName.PUBLISH.value), None)
        return _run_view(
            run_id, partition, manifests, published.artifact_uri if published else None
        )

    @app.get(f"{API_PREFIX}/datapacks", response_model=list[DataPackView], tags=["datapacks"])
    def datapacks(ctx=Depends(engine)) -> list[DataPackView]:
        rows = ctx.get("relational").query(
            "SELECT * FROM datapack ORDER BY published_at DESC LIMIT 100", {}
        )
        return [
            DataPackView(
                pack_id=str(row.get("pack_id") or str(row.get("digest", ""))[7:19]),
                run_id=str(row.get("run_id", "")),
                partition=row.get("partition"),
                created_at=str(row.get("published_at", "")),
                classification=str(row.get("classification", "internal")),
                policy_version=str(row.get("policy_version", "0")),
                record_count=int(row.get("record_count", 0) or 0),
                uri=str(row.get("artifact_uri", "")),
                published_uri=str(row.get("uri", "")),
            )
            for row in rows
        ]

    @app.get(f"{API_PREFIX}/lineage", response_model=LineageView, tags=["lineage"])
    def lineage(uri: str, ctx=Depends(engine)) -> LineageView:
        """**제품의 주장을 증명하는 엔드포인트.** 팩 하나로 원본까지 접힌다."""
        from ardp.core.contract import DataPackManifest, from_dict

        store = ctx.get("object")
        try:
            document = json.loads(store.get_bytes(store.key_for(uri)).decode("utf-8"))
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=404, detail=f"팩을 찾지 못했다: {uri}") from exc

        pack = from_dict(DataPackManifest, document["manifest"])
        return LineageView(
            pack_id=pack.pack_id,
            classification=pack.governance.classification if pack.governance else "unknown",
            policy_version=pack.governance.policy_version if pack.governance else "0",
            provenance=[ProvenanceView(**_fields(p, ProvenanceView)) for p in pack.provenance],
            lineage=[
                LineageEdgeView(
                    operation_id=e.operation_id,
                    step=e.step,
                    input_digests=list(e.input_digests),
                    output_digests=list(e.output_digests),
                )
                for e in pack.lineage
            ],
            execution=[ExecutionView(**_fields(e, ExecutionView)) for e in pack.execution],
        )

    @app.post(f"{API_PREFIX}/search", response_model=SearchResponse, tags=["search"])
    def search(payload: SearchRequest, ctx=Depends(engine)) -> SearchResponse:
        extractor = ctx.get("extractor")
        vector = extractor.embed([{"chunk_id": "_query", "text": payload.query}])[0]
        hits = ctx.get("vector").search(list(vector.vector), payload.limit)
        return SearchResponse(
            hits=[{"chunk_id": h["chunk_id"], "score": h["score"]} for h in hits],
            dimension=extractor.dimension,
        )

    if ctx is not None:
        _instrument(app, ctx)
    return app


def _fields(obj: Any, model: type) -> dict[str, Any]:
    return {name: getattr(obj, name, None) for name in model.model_fields}


def _run_view(run_id: str, partition: str | None, manifests: list, uri: str | None) -> RunView:
    return RunView(
        run_id=run_id,
        partition=partition,
        datapack_uri=uri,
        steps=[
            StepView(
                step=m.step,
                status=m.status,
                record_count=m.record_count,
                message=m.message,
                outputs=[
                    ArtifactView(
                        kind=o.kind,
                        uri=o.uri,
                        digest=o.digest,
                        record_count=o.record_count,
                        produced_by=o.produced_by,
                        produced_at=o.produced_at,
                    )
                    for o in m.outputs
                ],
            )
            for m in manifests
        ],
    )


#: uvicorn 진입점. 조립은 첫 요청에서 일어난다.
app = create_app()

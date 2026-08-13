"""Op = **엔진 호출 «한 번»**. 기능 그 자체가 아니다.

── 무엇을 담는가 ────────────────────────────────────────────────────
op 는 «무엇을 실행하라»는 요청과 그 요청의 «실행 정책»만 담는다.

    · 어떤 단계를 엔진에 요청하는가       (StepName — 문자열이 아니다)
    · 앞 단계의 «어떤 산출물»을 입력으로 주는가
    · 어느 풀(동시성 상한)에서 도는가
    · 실패하면 몇 번, 얼마 간격으로 다시 시도하는가

── 무엇을 담지 «않는가» ─────────────────────────────────────────────
파싱·청킹·임베딩·판정 같은 **기능 자체는 여기 없다.** 그것은 엔진 바이너리 안에 있다.

이 모듈은 컴파일되지 않은 파이썬 이미지로 배포된다. op 안에 기능을 넣는 순간
그 소스가 이 이미지로 따라 들어오고, 엔진을 Nuitka 로 컴파일해 감춘 의미가 사라진다.
검사: tests/architecture/test_09_orchestrator_thinness.py

── 이전 구조에서 무엇이 바뀌었나 ────────────────────────────────────
`submit(step, run_id, partition)` 이었다. 앞 단계의 산출물이 «전달되지 않았고»,
엔진이 저장소를 뒤져 찾아야 했다. 자산 그래프에는 간선이 그려져 있는데 실제 데이터
의존은 암묵적인 상태 — 계보를 제품 가치로 내세우면서 그 계보가 추정이었다.

지금은 앞 단계의 `StepManifest` 를 인자로 받아 그 안의 `ArtifactRef` 를
`StepRequest.inputs` 로 넘긴다. 그래서 **Dagster 가 그린 간선과 담당 컴포넌트가
읽는 것이 같다.**

── 「어디서 도는가」에서 「누가 담당하는가」로 ──────────────────────
예전에는 `JobRunnerPort` 가 inprocess/k8s 를 감췄다. ADR 0004 로 실행 단위가
컨테이너가 되면서 그 질문 자체가 사라졌고, `StepDispatcherPort` 가 대신
「이 단계는 어느 컴포넌트가 담당하는가」를 감춘다. **op 는 그대로다.**
"""

# `from __future__ import annotations` 를 쓰지 않는다 — 워크플로우 엔진이
# `context` 어노테이션을 «객체»로 검사하기 때문에 문자열이 되면 정의가 거부된다.
import dagster as dg
from ardp.app.orchestrator.resources import ArdpResource
from ardp.core.contract import StepManifest, StepName, StepRequest
from dagster import OpExecutionContext

#: 외부 의존(모델 게이트웨이·오브젝트 스토리지)은 흔들린다. 재시도는 정책이지 예외가 아니다.
NETWORK_RETRY = dg.RetryPolicy(max_retries=3, delay=5, backoff=dg.Backoff.EXPONENTIAL)
LOCAL_RETRY = dg.RetryPolicy(max_retries=1, delay=2)


def _invoke(
    context: OpExecutionContext,
    ardp: ArdpResource,
    step: StepName,
    *upstream: StepManifest,
) -> StepManifest:
    """모든 op 가 통과하는 한 겹. 다른 실행 경로를 만들지 않는다.

    앞 단계 매니페스트의 산출물을 그대로 입력 참조로 넘긴다. 여기서 «고르지» 않는다 —
    어떤 종류가 필요한지는 엔진의 단계 정의가 알고, 그것이 아는 것이 옳다.
    """
    request = StepRequest(
        run_id=context.run_id,
        step=step.value,
        partition=context.partition_key,
        inputs=tuple(ref for manifest in upstream for ref in manifest.outputs),
        operation_version=ardp.operation_version(step.value),
    )
    result = ardp.submit(request)
    context.log.info(f"{step.value}: {result.record_count} records → {result.artifact_uri}")
    return result


# ── Extract Processor 내부 — 세 번의 엔진 호출 ────────────────────────
# 나눈 이유: 재시도 단위(임베딩만 실패했는데 파싱부터 다시 하지 않는다)와
# 풀 분리(파싱은 CPU, 임베딩은 GPU 대기라 상한이 다르다).
@dg.op(pool="extract", retry_policy=LOCAL_RETRY, description="Doc Processing — 원문 파싱")
def parse_documents(
    context: OpExecutionContext, ardp: ArdpResource, collected: StepManifest
) -> StepManifest:
    return _invoke(context, ardp, StepName.PARSE, collected)


@dg.op(pool="extract", retry_policy=LOCAL_RETRY, description="Feature Processing — 청킹")
def chunk_documents(
    context: OpExecutionContext, ardp: ArdpResource, parsed: StepManifest
) -> StepManifest:
    return _invoke(context, ardp, StepName.CHUNK, parsed)


@dg.op(pool="embed", retry_policy=NETWORK_RETRY, description="임베딩")
def embed_chunks(
    context: OpExecutionContext, ardp: ArdpResource, chunked: StepManifest
) -> StepManifest:
    """가장 비싼 단계. 여기만 따로 재시도할 수 있다는 것이 op 를 나눈 이유다."""
    return _invoke(context, ardp, StepName.EMBED, chunked)


# ── Domain Agent 내부 — 의미와 관계는 실패 양상이 다르다 ──────────────
@dg.op(pool="llm", retry_policy=NETWORK_RETRY, description="Semantic Analysis")
def analyze_semantics(
    context: OpExecutionContext, ardp: ArdpResource, chunked: StepManifest
) -> StepManifest:
    return _invoke(context, ardp, StepName.ANALYZE_SEMANTICS, chunked)


@dg.op(pool="llm", retry_policy=NETWORK_RETRY, description="Relation Analysis")
def analyze_relations(
    context: OpExecutionContext,
    ardp: ArdpResource,
    chunked: StepManifest,
    semantics: StepManifest,
) -> StepManifest:
    return _invoke(context, ardp, StepName.ANALYZE_RELATIONS, chunked, semantics)

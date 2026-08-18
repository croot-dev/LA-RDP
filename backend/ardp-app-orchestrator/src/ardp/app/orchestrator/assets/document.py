"""문서 도메인 자산 — Raw → AI Ready Data.

    raw_documents ─▶ extracted_chunks ─▶ domain_analyses ─▶ governance_decisions
                                                                    │
                                              curated_bundle ◀──────┘
                                                    │
                                              ai_ready_dataset

**자산 본문은 «요청»뿐이다.** 산출물의 내용은 엔진의 책임이고, 여기서 검증하는 것은
누구에게 무엇을 어떤 순서로 요청했는가뿐이다 (test_09 가 본문 20줄을 강제한다).

자산이 돌려주는 것은 `StepManifest` — 데이터가 아니라 «어디에 있는지 + 어떻게
만들어졌는지»다. IOManager 가 이것을 봉투로 나르며, 16KB 상한이 데이터 유입을 막는다.

`owners` 와 `code_version` 이 필수인 이유: 계보를 제품 가치로 내세우면서
「이 자산 누구 거야」와 「어떤 버전이 만들었어」가 비어 있으면 말이 되지 않는다.
"""

# `from __future__ import annotations` 를 쓰지 않는다 — 워크플로우 엔진이
# `context` 어노테이션을 «객체»로 검사하기 때문에 문자열이 되면 정의가 거부된다.
import dagster as dg
from ardp.app.orchestrator import ops
from ardp.app.orchestrator.partitions import BACKFILL_POLICY, document_partitions
from ardp.app.orchestrator.resources import ArdpResource
from ardp.core.contract import StepName
from dagster import AssetExecutionContext

CODE_VERSION = "1"
OWNERS = ["team:ardp-platform"]

_asset = dict(
    partitions_def=document_partitions,
    backfill_policy=BACKFILL_POLICY,
    owners=OWNERS,
    code_version=CODE_VERSION,
    group_name="document",
)


@dg.asset(pool="io_heavy", description="Connector — 원천에서 받아 온 것", **_asset)
def raw_documents(context: AssetExecutionContext, ardp: ArdpResource):
    """수집. 파티션의 원천 축이 수집 범위가 된다 — 전량 재처리를 막는 첫 지점."""
    return ops._invoke(context, ardp, StepName.COLLECT)


# @dg.graph_asset(description="Extract Processor — 파싱·청킹·임베딩", **_asset)
# def extracted_chunks(raw_documents):
#     """엔진 호출 세 번. **graph_asset 은 op 를 «잇기만» 한다.**"""
#     return ops.embed_chunks(ops.chunk_documents(ops.parse_documents(raw_documents)))


# @dg.graph_asset(description="Domain Agent — 의미·관계", **_asset)
# def domain_analyses(extracted_chunks):
#     """의미와 관계는 실패 양상이 달라 op 가 둘이다."""
#     return ops.analyze_relations(extracted_chunks, ops.analyze_semantics(extracted_chunks))


# @dg.asset(pool="io_heavy", description="Governance Manager — 판정과 근거", **_asset)
# def governance_decisions(context: AssetExecutionContext, ardp: ArdpResource, domain_analyses):
#     return ops._invoke(context, ardp, StepName.GOVERN, domain_analyses)


# @dg.asset(pool="io_heavy", description="Data Packager — AIReadyDataPack 봉인", **_asset)
# def curated_bundle(context: AssetExecutionContext, ardp: ArdpResource, governance_decisions):
#     return ops._invoke(context, ardp, StepName.PACKAGE, governance_decisions)


# @dg.asset(pool="io_heavy", description="Dataset Publisher — 팩을 찾을 수 있게", **_asset)
# def ai_ready_dataset(context: AssetExecutionContext, ardp: ArdpResource, curated_bundle):
#     return ops._invoke(context, ardp, StepName.PUBLISH, curated_bundle)


# ── 자산 체크 ─────────────────────────────────────────────────────────
# 여기 둘이 있었다 — 「선언된 임베딩 계약 = 실제 산출」과 「우회된 포트 없이
# 만들어졌는가」. 둘 다 `JobRunnerPort.last_report()` 가 주던 판정 자료에 기대고
# 있었고, ADR 0004 로 그 포트와 자료가 함께 사라졌다.
#
# **되살리지 않고 지운다.** 언제나 실패하는 체크는 사람이 꺼 버리고, 꺼진 체크는
# 근거가 생겼을 때 다시 켜지지 않는다. 담당 컴포넌트(외주 추출기)가 붙어
# 응답에 임베딩 계약을 실어 주기 시작하면, 그때 «그 응답을 근거로» 되살린다.
#
# 그때까지 이 자리가 비어 있다는 사실 자체가 「무엇이 아직 검증되지 않는가」를 말한다.

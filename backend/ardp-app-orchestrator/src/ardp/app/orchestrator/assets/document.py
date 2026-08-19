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


# ── 아직 없는 자산 ────────────────────────────────────────────────────
# `extracted_chunks`(파싱·청킹·임베딩) · `domain_analyses`(의미·관계) ·
# `governance_decisions` · `curated_bundle` · `ai_ready_dataset` 가 여기 온다.
#
# **주석으로 «대기»시키지 않는다.** 주석 처리된 자산은 「구현됐는데 꺼져 있는 것」처럼
# 읽히고, 되살릴 때 그 코드가 지금 계약에 맞는지 아무도 모른다. 담당표
# (`dispatcher.COMPONENT_OF`)의 빈 줄이 이미 「아직 담당이 없다」를 말하고 있으므로,
# 같은 사실을 두 곳에 적지 않는다.
#
# 담당 컴포넌트가 붙으면 그 줄을 채우고 자산을 «그때» 쓴다. ops.py 에는 호출이
# 이미 있으므로 자산 본문은 한 줄이다.
#
# ── 자산 체크도 마찬가지다 ───────────────────────────────────────────
# 「선언된 임베딩 계약 = 실제 산출」과 「우회된 포트 없이 만들어졌는가」 둘이 있었다.
# `JobRunnerPort.last_report()` 가 주던 판정 자료에 기대고 있었고, ADR 0004 로 그
# 포트와 자료가 함께 사라졌다. 언제나 실패하는 체크는 사람이 꺼 버리고, 꺼진 체크는
# 근거가 생겼을 때 다시 켜지지 않는다. 외주 추출기가 응답에 임베딩 계약을 실어 주기
# 시작하면 그때 «그 응답을 근거로» 되살린다.

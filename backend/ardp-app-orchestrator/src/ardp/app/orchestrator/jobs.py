"""잡 — «어떤 자산 묶음을» 한 번에 돌릴지 고른다.

자산이 무엇을 하는지는 여기서 정하지 않는다. 선택(selection)만 정한다.
백필·부분 재처리가 필요해지면 여기 잡이 늘어나고, 자산 파일은 그대로다.
"""

from __future__ import annotations

import dagster as dg
from ardp.app.orchestrator import partitions

ai_ready_pipeline = dg.define_asset_job(
    name="ai_ready_pipeline",
    selection=dg.AssetSelection.all(),
    partitions_def=partitions.document_partitions,
    description="Raw → AI Ready Data — 파티션 하나(날짜 × 원천) 단위",
)

# #: 모델·프롬프트만 바뀌었을 때. 수집과 추출을 다시 하지 않는다.
# #: 자산 키를 «하나씩» 적는다 — 리스트 하나를 넘기면 경로가 합쳐진 단일 키로 해석된다.
# reanalyze_only = dg.define_asset_job(
#     name="reanalyze_only",
#     selection=dg.AssetSelection.assets("domain_analyses").downstream(),
#     partitions_def=partitions.document_partitions,
#     description="의미분석 이후만 재처리 — 수집·추출 결과를 재사용",
# )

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

# 부분 재처리 잡(`reanalyze_only` 등)은 그 대상 자산이 생길 때 같이 만든다.
# 없는 자산을 고르는 잡은 정의 로드에서 죽는다 — 주석으로 두면 그 사실도 안 보인다.

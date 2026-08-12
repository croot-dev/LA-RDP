"""스케줄 — «언제» 도는지만 정한다. «무엇을» 하는지는 자산이 정한다.

기본 상태는 항상 STOPPED 다. 켜는 것은 «배포의 결정»이지 코드의 결정이 아니다.
개발서버에 배포했다고 야간 배치가 저절로 도는 일은 없어야 한다.

파티션이 있으므로 «전량»이 아니라 «어제치»가 돈다.
전량 재처리가 필요하면 그것은 스케줄이 아니라 백필이다.
"""

from __future__ import annotations

import dagster as dg
from ardp.app.orchestrator.jobs import ai_ready_pipeline

#: 파티션 스케줄 — 어제 날짜 파티션만 돈다. 전량이 아니다.
nightly = dg.build_schedule_from_partitioned_job(
    job=ai_ready_pipeline,
    hour_of_day=2,
    minute_of_hour=0,
    default_status=dg.DefaultScheduleStatus.STOPPED,
)

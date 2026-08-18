"""ardp-app-pipeline — 상태 기반 컨베이어.

**Dagster job 하나 = 파이프라인 단계 하나 = 상태 전이 하나.**

각 단계는 자기 상태의 파일을 선점해 한 칸 전진시키고 종료한다. 다음 단계를
호출하지 않는다 — 파이프라인의 연결은 코드가 아니라 `ardp.pipeline_file.status`
안에 있다.

설계를 지배한 두 사실:

  1. Job 하나에 파일이 1만~100만 건이다
  2. 외주(추출·분석) 소요시간이 1분~1시간이고 예측 불가하다

이 둘이 「파일마다 런」·「Job마다 런」·「한 런이 전 구간 담당」을 모두 탈락시켰다.

이 패키지에서 dagster 를 아는 곳은 `dagster/` 폴더 하나다. 나머지는 평범한
파이썬이라 엔진 없이 테스트되고, 엔진을 바꾸면 그 폴더만 버린다.
"""

from __future__ import annotations

from .state import (
    STAGES,
    Connection,
    FileEvent,
    Job,
    JobFile,
    PipelineFile,
    Stage,
    StageResult,
    Status,
    Step,
)

__all__ = [
    "STAGES",
    "Connection",
    "FileEvent",
    "Job",
    "JobFile",
    "PipelineFile",
    "Stage",
    "StageResult",
    "Status",
    "Step",
]

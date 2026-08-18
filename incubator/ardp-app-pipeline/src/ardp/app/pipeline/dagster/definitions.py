"""진입점 — `Definitions` 조립만 한다, 로직 없음.

자산(`@asset`)을 쓰지 않는 이유: 이 설계에서 단계는 서로를 «호출하지 않는다».
자산 그래프는 「A 가 끝나야 B」를 표현하는 물건인데, 여기서 그 연결은 DB 의
`status` 안에 있다. 자산으로 그리면 Dagster UI 에 없는 의존을 그려 놓고
사람이 그것을 믿게 된다.

    Runs 목록이 곧 처리 이력이다 — 그것이 이 설계에서 Dagster 가 보여줄 수 있는 전부다.
    Job 진행률 · 파일의 여정은 `pipeline_file` 조회이고, 우리 화면의 몫이다.
"""

from __future__ import annotations

from dagster import Definitions

from .jobs import (
    analyze_poll_job,
    analyze_submit_job,
    discover_job,
    extract_poll_job,
    extract_submit_job,
    finalize_job,
    ingest_job,
)
from .schedules import analyze_poll_backup, extract_poll_backup
from .sensors import (
    analyze_poll_sensor,
    analyze_submit_sensor,
    discover_sensor,
    extract_poll_sensor,
    extract_submit_sensor,
    finalize_sensor,
    ingest_sensor,
)

defs = Definitions(
    jobs=[
        discover_job,
        ingest_job,
        extract_submit_job,
        extract_poll_job,
        analyze_submit_job,
        analyze_poll_job,
        finalize_job,
    ],
    sensors=[
        discover_sensor,
        ingest_sensor,
        extract_submit_sensor,
        extract_poll_sensor,
        analyze_submit_sensor,
        analyze_poll_sensor,
        finalize_sensor,
    ],
    schedules=[extract_poll_backup, analyze_poll_backup],
)

__all__ = ["defs"]

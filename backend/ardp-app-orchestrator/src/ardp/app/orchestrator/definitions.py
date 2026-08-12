"""코드 로케이션 진입점. `workspace.yaml` 이 이 모듈을 가리킨다.

Dagster 가 아는 ARDP 의 «전부»가 여기 모인다 — 자산 · 체크 · 잡 · 스케줄 · 리소스.
**이 파일에는 선언만 있고 로직이 없다.** 길어지면 로직이 새어 들어오는 신호다.
"""

from __future__ import annotations

import dagster as dg
from ardp.app.orchestrator import assets, jobs, schedules, sensors
from ardp.app.orchestrator.io_manager import PointerIOManager
from ardp.app.orchestrator.resources import ArdpResource

# ── executor — op 를 «어디서» 돌릴지 ──────────────────────────────────
# run_launcher 는 «런 하나에 파드 하나», executor 는 «op 하나에 파드 하나»다.
# op 로 나눈 이유(파드 크기·재시도 분리)는 executor 가 있어야 실현된다.
# 로컬은 멀티프로세스로 충분하므로 값은 config 가 정한다 — 여기서 분기하지 않는다.
_executor = dg.multi_or_in_process_executor

_ardp = ArdpResource()

defs = dg.Definitions(
    assets=dg.load_assets_from_package_module(assets),
    asset_checks=dg.load_asset_checks_from_package_module(assets),
    jobs=[jobs.ai_ready_pipeline, jobs.reanalyze_only],
    executor=_executor,
    schedules=[schedules.nightly],
    sensors=[sensors.source_discovery, sensors.document_arrival, sensors.run_failure_alert],
    resources={
        "ardp": _ardp,
        # 기본 IOManager 를 «반드시» 덮는다. fs_io_manager 는 파드가 갈리면 깨진다.
        # ardp 를 명시적으로 넘긴다 — 선언되지 않은 리소스는 IOManager 에 주입되지 않는다.
        "io_manager": PointerIOManager(ardp=_ardp),
    },
)

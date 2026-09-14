"""우리 run 과 엔진 run 을 잇는 연결은 «집는 순간»에 생긴다 (010).

엔진 실행 하나가 run 을 CHUNK_SIZE 만큼 묶어 집으므로(1:N) 우리 run_id 를 엔진 run_id 로
쓸 수 없고, 반대로 엔진 실행 ID 를 집는 행에 적는다. 그 값은 `run_submit(run_ref=…)` 로
들어와 `run_stage` 를 지나 `claim(dispatch_engine_run_id=…)` 까지 «그대로» 도달해야 한다 — 어느
한 칸이라도 떨어뜨리면 연결은 조용히 NULL 이 되고, 아무 검사도 그것을 잡지 않는다.
"""

from __future__ import annotations

from ardp_app_orchestrator.stages.runner import run_stage
from ardp_app_orchestrator.stages.table import stage_of


class Repo:
    def __init__(self) -> None:
        self.seen: dict = {}

    def claim(self, module, *, limit, stale_minutes, dispatch_engine_run_id=None):
        self.seen = {
            "limit": limit,
            "stale": stale_minutes,
            "dispatch_engine_run_id": dispatch_engine_run_id,
        }
        return []


def test_run_stage_hands_the_engine_run_id_to_claim() -> None:
    repo = Repo()
    stage = stage_of("ardp-connector", "main")
    assert stage is not None

    run_stage(
        stage,
        repo,
        lambda batch: [],
        module=object(),
        limit=5,
        on_closed=lambda run: None,
        dispatch_engine_run_id="50413d60-c137-4910-b78a-5161373ed828",
    )

    assert repo.seen["dispatch_engine_run_id"] == "50413d60-c137-4910-b78a-5161373ed828"


def test_without_an_engine_the_link_is_simply_absent() -> None:
    """엔진 밖에서(테스트 · 손으로) 돌리면 None — 예외가 아니라 «모른다»다."""
    repo = Repo()
    stage = stage_of("ardp-connector", "main")
    assert stage is not None

    run_stage(stage, repo, lambda batch: [], module=object(), limit=1, on_closed=lambda run: None)

    assert repo.seen["dispatch_engine_run_id"] is None

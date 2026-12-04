"""단계 전송의 공통 절차. 선점 · 상태 반영 · 커밋 시점을 한 곳에서 결정.

    claim (커밋) → work (I/O) → run 마다 release · fail · 성공 반영 후 커밋

- 단계마다 다른 것은 `work` 하나. 결과는 전송(`None`) 또는 미전송(예외) 둘뿐
- 실패는 run 단위로 격리. 1건 실패가 배치의 나머지 전송을 막지 않음
- 런이 중간에 죽으면 보낸 run 은 그대로 남고 남은 선점은 만료(`stale_claim_minutes`) 후 회수
- 시도 이력은 `fail()` · 콜백이 남긴 행. run 사이의 계보는 `orc_run_edge` 이며 다음 run 을
  여는 쪽(`external.open_next`)이 함께 기록
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from ..adapters.component import Permanent, Transient
from ..state import Run
from .table import Stage, StageResult

#: 배치를 받아 `(run, 결과)` 를 내는 전송 함수. 결과가 `None` 이면 전송, 예외면 그 run 만 격리.
Work = Callable[[Sequence[Run]], Iterable[tuple[Run, "None | Exception"]]]


def run_stage(
    stage: Stage,
    repo: Any,
    work: Work,
    *,
    module: Any = None,
    limit: int = 0,
    stale_claim_minutes: int = 30,
    max_attempt: int = 3,
    batch: Sequence[Run] | None = None,
    on_closed: Callable[[Run], None],
    dispatch_engine_run_id: str | None = None,
    backoff_base_seconds: float = 0,
    backoff_max_seconds: float = 0,
) -> StageResult:
    """단계 하나의 대기열을 1회 전송. 다음 단계는 미호출.

    반환 시점에 보낸 run 은 컨테이너가 처리 중. 다음 단계 run 은 콜백이 생성.

    Args:
        stage: 전송할 단계.
        repo: `Transitions`. 선점 · 상태 반영 · 커밋 담당.
        work: 배치를 전송하는 함수 (`Work`).
        module: `claim` 에 넘길 카탈로그 모듈 (`ModuleRef`).
        limit: 이번에 선점할 최대 건수.
        stale_claim_minutes: 이 시간이 지난 선점은 다시 선점 가능.
        max_attempt: 일반 실패 시 다음 시도를 여는 한계.
        batch: 지정 시 선점 없이 이 run 들을 전송. 테스트용.
        on_closed: 전송 중 실패가 확정된 run 의 뒤처리. 이 함수는 설정과 표를 모르므로
            호출자가 전달 (`external.close_run`).
        dispatch_engine_run_id: 이 전송을 돌리는 엔진 run ID. `claim` 이 선점한 행에 기록해
            우리 run 과 엔진 run 을 연결.
        backoff_base_seconds: 일반 실패 후 다음 시도 지연의 기준값. 0 이면 지연 없음.
        backoff_max_seconds: 다음 시도 지연의 상한.
    """
    if batch is None:
        batch = repo.claim(
            module,
            limit=limit,
            stale_minutes=stale_claim_minutes,
            dispatch_engine_run_id=dispatch_engine_run_id,
        )

    result = StageResult(stage=f"{stage.component_nm}/{stage.module_nm}", claimed=len(batch))
    if not batch:
        return result

    for run, outcome in work(batch):
        try:
            _apply(
                repo,
                run,
                outcome,
                result,
                max_attempt,
                on_closed,
                backoff=(backoff_base_seconds, backoff_max_seconds),
            )
        except Exception:
            # 반영 실패 시 그 run 의 트랜잭션만 롤백하고 런을 중단. 무시하면 상태와 이력이
            # 어긋난 채 남기 때문.
            repo.rollback()
            raise
    return result


def _apply(
    repo: Any,
    run: Run,
    outcome: None | Exception,
    result: StageResult,
    max_attempt: int,
    on_closed: Callable[[Run], None],
    *,
    backoff: tuple[float, float] = (0, 0),
) -> None:
    # ── 일시적 불가: 실패가 아님 ─────────────────────────────────────
    # 429 · 연결 거부 · 503 · 보류 · 판 스냅샷 대기가 해당. 고장이 아니라 시도로 미집계.
    # 429 만 여기서 처리하면 컨테이너 교체가 90초(센서 30초 × 재시도 한계 3회)만 걸려도
    # 그 배치가 영구 FAILED 로 격리되기 때문.
    if isinstance(outcome, Transient):
        # 선점만 해제. 행이 `REQUESTED` 그대로라 되돌릴 것 없음.
        # ddl/020: 지연(429 의 Retry-After 등)이 있으면 그 시간 동안 재선점 금지.
        delay = getattr(outcome, "delay_seconds", None)
        if delay:
            repo.release(run.run_id, attempt_seq=run.attempt_seq, delay_seconds=delay)
        else:
            repo.release(run.run_id, attempt_seq=run.attempt_seq)
        repo.commit()
        result.skipped += 1
        # 사유를 그대로 기록. `과부하` 로 고정하면 컴포넌트 다운이 과부하로 잘못 남기 때문.
        result.note = f"{outcome} — 다음 주기 재시도"
        return

    # ── 실패: run 단위 격리 ─────────────────────────────────────────
    # `Permanent`(400 · 404 · 409 · 422 · accepted=false)는 시도 횟수와 무관하게 즉시 확정.
    # 일반 실패(5xx 등)는 `fail()` 이 시도 행을 닫고 한계 안이면 다음 시도 행을 생성.
    if isinstance(outcome, Exception):
        # ddl/020: 백오프 설정 시 다음 시도를 그만큼 지연. 미설정 시 즉시.
        base, ceiling = backoff
        extra = {"backoff_base_seconds": base, "backoff_max_seconds": ceiling} if base else {}
        confirmed = repo.fail(
            run.run_id,
            status_msg=f"{type(outcome).__name__}: {outcome}",
            max_attempt=max_attempt,
            permanent=isinstance(outcome, Permanent),
            # 이 시도만 대상. 늦게 판정된 실패가 그 사이 열린 다음 시도를 닫지 않게 하기 위함.
            attempt_seq=run.attempt_seq,
            **extra,
        )
        if confirmed:
            # run 이 terminal 이 되는 경로 중 하나 (`OR-101`). 없으면 마지막 run 이 전송 중
            # 실패한 Job 이 `RUNNING` 으로 남음.
            on_closed(run)
        repo.commit()
        result.failed += 1
        return

    # ── 전송 성공 ───────────────────────────────────────────────────
    # `mark_running()` 은 `work` 안에서 202 직후 호출됨. 상태 이동과 커밋이 같은 트랜잭션이어야
    # 보냈는데 대기열에 남은 run 이 생기지 않음.
    # `COMPLETED` 전이와 다음 단계 run 생성은 콜백 트랜잭션 담당.
    repo.commit()
    result.succeeded += 1


__all__ = ["Work", "run_stage"]

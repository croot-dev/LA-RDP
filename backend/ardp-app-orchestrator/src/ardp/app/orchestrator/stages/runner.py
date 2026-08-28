"""단계 공통 골격 — 선점 프로토콜이 사는 곳

    claim (커밋) → work (순수 I/O) → run 마다 mark_running · release · fail + 커밋

- 모든 단계가 이 함수를 통과. 단계마다 다른 것은 `work` 하나
- 선점 · 전이 · 계보 기록 · 커밋 시점이 여기 한 곳에서 결정
- `work` 의 결과는 둘뿐 — 보냈다(`None`) · 못 보냈다(예외)
- 1건이 실패했다고 나머지 499건을 버리지 않음
- 런이 죽으면 보낸 것은 남고 잔여 선점은 만료로 회수됨
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from ardp.app.orchestrator.adapters.component import Permanent, Transient
from ardp.app.orchestrator.state import EventStatus, PipelineRun, RunEvent

from .table import Stage, StageResult

#: 배치를 받아 (run, 결과) 를 흘림. 결과가 `None` = 보냄, 예외 = 그 run 만 격리.
#: **1건이 실패했다고 나머지 499건을 버리지 않음.**
Work = Callable[[Sequence[PipelineRun]], Iterable[tuple[PipelineRun, "None | Exception"]]]


def run_stage(
    stage: Stage,
    repo: Any,
    work: Work,
    *,
    run_ref: str,
    limit: int,
    stale_claim_minutes: int,
    max_attempt: int,
    batch: Sequence[PipelineRun] | None = None,
) -> StageResult:
    """단계 1개를 1회 실행. **다음 단계를 호출하지 않음.**

    - 연결은 코드가 아니라 DB 안에 있음
    - 이 함수가 끝나면 보낸 run 은 컨테이너가 처리 중
    - 그게 끝나면 **콜백이** 다음 단계 run 을 생성. 누가 언제 집어가든 무관
    """
    if batch is None:
        batch = repo.claim(
            limit=limit,
            run_ref=run_ref,
            stale_minutes=stale_claim_minutes,
            component_id=stage.component_id,
            run=stage.run,
        )

    result = StageResult(stage=f"{stage.component_id}/{stage.run}", claimed=len(batch))
    if not batch:
        return result

    for run, outcome in work(batch):
        try:
            _apply(repo, run, outcome, result, run_ref, max_attempt)
        except Exception:
            #: 반영 자체가 깨지면 그 run 의 트랜잭션만 롤백하고 런을 세움.
            #: 조용히 넘어가면 상태와 계보가 갈라진 채로 남음.
            repo.rollback()
            raise
    return result


def _apply(
    repo: Any,
    run: PipelineRun,
    outcome: None | Exception,
    result: StageResult,
    run_ref: str,
    max_attempt: int,
) -> None:
    # ── 일시적 — 실패가 «아님» ───────────────────────────────────────
    # 429(바쁘다) · 연결 거부(없다) · health 비정상이 여기로 옴.
    # 전부 「지금은 안 된다」이지 「고장」이 아니므로 `attempt` 안 올림.
    #
    # 이 분기가 429 만 잡으면, 컨테이너 교체가 90초만 걸려도
    # (센서 30초 × 재시도 한계 3회) 그 배치가 영구 FAILED 로 격리됨.
    if isinstance(outcome, Transient):
        #: 선점만 해제. **행이 `REQUESTED` 그대로라 되돌릴 것 없음.**
        repo.release(run.run_id)
        repo.commit()
        result.skipped += 1
        #: 사유를 «그대로» 실음. 「과부하」로 고정하면 실제로는 컴포넌트가
        #: 죽어 있는데 로그에는 바빴던 것으로 남음 — 다른 사건.
        result.note = f"{outcome} — 다음 주기 재시도"
        return

    # ── 실패 — run 단위 격리 ────────────────────────────────────────
    # `Permanent`(400·404·409·422 · accepted=false)는 `attempt` 와 무관하게 1회에 확정.
    # 일반 실패(5xx)는 `fail()` 이 `attempt` 를 올리고 한계에서 확정.
    if isinstance(outcome, Exception):
        message = f"{type(outcome).__name__}: {outcome}"
        confirmed = repo.fail(
            run.run_id,
            error=message,
            max_attempt=max_attempt,
            permanent=isinstance(outcome, Permanent),
        )
        if confirmed:
            repo.record(
                RunEvent(
                    run_id=run.run_id,
                    status=EventStatus.FAILED,
                    attempt=run.attempt,
                    error=message,
                    engine_run_ref=run_ref,
                )
            )
            #: **run 이 terminal 이 되는 네 경로 중 하나** (`OR-101`).
            #: 여기가 없으면 마지막 run 이 제출 중 실패한 Job 이 영원히 `RUNNING`.
            repo.settle_job(run.job_id)
        repo.commit()
        result.failed += 1
        return

    # ── 보냈다 ───────────────────────────────────────────────────────
    # `mark_running()` 이 상태 이동 · `attempt` +1 · STARTED 기록을 함 —
    # 셋이 «같은 트랜잭션». 나뉘면 보냈는데 계보에 없는 run 이 생김.
    #
    # **전진은 여기까지.** `COMPLETED` 로 옮기는 것은 콜백의 일이고,
    # 다음 단계 run 을 만드는 것도 그 트랜잭션.
    repo.commit()
    result.succeeded += 1


__all__ = ["Work", "run_stage"]

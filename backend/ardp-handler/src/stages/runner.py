"""단계 공통 골격 — 선점 프로토콜이 사는 곳

    claim (커밋) → work (순수 I/O) → run 마다 mark_running · release · fail + 커밋

- 모든 단계가 이 함수를 통과. 단계마다 다른 것은 `work` 하나
- 선점 · 전이 · 커밋 시점이 여기 한 곳에서 결정
- `work` 의 결과는 둘뿐 — 보냈다(`None`) · 못 보냈다(예외)
- 1건이 실패했다고 나머지 499건을 버리지 않음
- 런이 죽으면 보낸 것은 남고 잔여 선점은 만료로 회수됨
- 시도 이력은 `fail()`·콜백이 남긴 행이 말한다. 실행 «사이»의 계보(어느 run 의
  산출물을 먹었나)는 `orc_run_edge` 이고, 다음 run 을 여는 콜백이 같이 쓴다
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from ..adapters.component import Permanent, Transient
from ..state import Run
from .table import Stage, StageResult

#: 배치를 받아 (run, 결과) 를 흘림. 결과가 `None` = 보냄, 예외 = 그 run 만 격리.
#: **1건이 실패했다고 나머지 499건을 버리지 않음.**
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
    """단계 1개를 1회 실행. **다음 단계를 호출하지 않음.**

    - 연결은 코드가 아니라 DB 안에 있음
    - 이 함수가 끝나면 보낸 run 은 컨테이너가 처리 중
    - 그게 끝나면 **콜백이** 다음 단계 run 을 생성. 누가 언제 집어가든 무관
    - `on_closed` 는 제출 중 실패가 확정된 run 의 뒤처리다. 이 함수는 설정도 표도
      모르므로 호출자가 넘긴다 (`external.close_run`)
    - `dispatch_engine_run_id` 는 이 실행을 돌리는 엔진 run — `claim` 이 집는 행에 찍어
      우리 run 과 엔진 run 을 잇는다. 이 함수는 엔진을 모르므로 문자열로만 받는다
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
            #: 반영 자체가 깨지면 그 run 의 트랜잭션만 롤백하고 런을 세움.
            #: 조용히 넘어가면 상태와 이력이 갈라진 채로 남음.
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
    # ── 일시적 — 실패가 «아님» ───────────────────────────────────────
    # 429(바쁘다) · 연결 거부(없다) · health 비정상이 여기로 옴.
    # 전부 「지금은 안 된다」이지 「고장」이 아니므로 시도로 안 셈.
    #
    # 이 분기가 429 만 잡으면, 컨테이너 교체가 90초만 걸려도
    # (센서 30초 × 재시도 한계 3회) 그 배치가 영구 FAILED 로 격리됨.
    if isinstance(outcome, Transient):
        #: 선점만 해제. **행이 `REQUESTED` 그대로라 되돌릴 것 없음.**
        #: 020 — 429 의 Retry-After 같은 지연이 실려 오면 그만큼 다시 집지 않는다.
        delay = getattr(outcome, "delay_seconds", None)
        if delay:
            repo.release(run.run_id, attempt_seq=run.attempt_seq, delay_seconds=delay)
        else:
            repo.release(run.run_id, attempt_seq=run.attempt_seq)
        repo.commit()
        result.skipped += 1
        #: 사유를 «그대로» 실음. 「과부하」로 고정하면 실제로는 컴포넌트가
        #: 죽어 있는데 로그에는 바빴던 것으로 남음 — 다른 사건.
        result.note = f"{outcome} — 다음 주기 재시도"
        return

    # ── 실패 — run 단위 격리 ────────────────────────────────────────
    # `Permanent`(400·404·409·422 · accepted=false)는 시도와 무관하게 1회에 확정.
    # 일반 실패(5xx)는 `fail()` 이 시도 행을 닫고 한계 안이면 다음 행을 연다.
    if isinstance(outcome, Exception):
        #: 020 — 백오프가 켜져 있으면 다음 시도를 그만큼 미룬다. 꺼져 있으면 지금처럼 바로.
        base, ceiling = backoff
        extra = {"backoff_base_seconds": base, "backoff_max_seconds": ceiling} if base else {}
        confirmed = repo.fail(
            run.run_id,
            status_msg=f"{type(outcome).__name__}: {outcome}",
            max_attempt=max_attempt,
            permanent=isinstance(outcome, Permanent),
            #: **이 시도만.** 늦게 판정된 실패가 그 사이 열린 다음 시도를 닫지 않는다.
            attempt_seq=run.attempt_seq,
            **extra,
        )
        if confirmed:
            #: run 이 terminal 이 되는 경로 중 하나 (`OR-101`). 뒤처리는 한 함수가 맡는다.
            #: 여기가 없으면 마지막 run 이 제출 중 실패한 Job 이 영원히 `RUNNING`.
            on_closed(run)
        repo.commit()
        result.failed += 1
        return

    # ── 보냈다 ───────────────────────────────────────────────────────
    # `mark_running()` 은 `work` 안에서 202 직후에 이미 불렸다 — 상태 이동과
    # 커밋이 «같은 트랜잭션». 나뉘면 보냈는데 대기열에 남은 run 이 생김.
    #
    # **전진은 여기까지.** `COMPLETED` 로 옮기는 것은 콜백의 일이고,
    # 다음 단계 run 을 만드는 것도 그 트랜잭션.
    repo.commit()
    result.succeeded += 1


__all__ = ["Work", "run_stage"]

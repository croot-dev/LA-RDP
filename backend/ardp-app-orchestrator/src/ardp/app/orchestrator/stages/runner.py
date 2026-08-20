"""단계 공통 골격 — **선점 프로토콜이 실제로 사는 곳.**

모든 단계가 이 함수를 통과한다. 단계마다 다른 것은 「파일 하나로 무엇을
하는가」뿐이고, 선점 · 전이 · 이벤트 기록 · 커밋 시점은 여기 한 곳에서 정해진다.
단계마다 따로 쓰면 여러 벌이 되고, 그중 하나가 커밋을 빠뜨려도 아무도 모른다.

    ┌ claim (커밋 — 여기서 DB 잠금을 놓는다)
    │
    ├ work  (스레드풀 · 순수 I/O · DB 를 «건드리지 않는다»)
    │
    └ 파일마다: complete + record + 커밋

런이 죽으면 완료분은 남고 잔여 선점은 만료로 회수된다 (ADR 0011 §3).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from ardp.app.orchestrator.adapters.component import Transient
from ardp.app.orchestrator.state import EventStatus, FileEvent, PipelineFile

from .table import Stage, StageResult


@dataclass(slots=True)
class Outcome:
    """단계가 파일 하나에 대해 «DB 에 반영할» 것. 그 밖의 것은 담지 않는다."""

    fields: dict[str, Any] = field(default_factory=dict)

    input_uri: list[str] = field(default_factory=list)
    output_uri: list[str] = field(default_factory=list)
    external_job_ref: str | None = None
    component_version: str | None = None
    policy_version: str | None = None

    #: 제출 단계는 STARTED 로 남긴다 — 단계가 «시작»됐을 뿐 끝나지 않았다.
    event_status: EventStatus = EventStatus.SUCCEEDED

    #: 전이하지 않고 컬럼만 갱신한다. 폴링에서 아직 `running` 인 건이 이것이다.
    hold: bool = False


#: 배치를 받아 (파일, 결과) 를 흘린다. 결과가 예외면 그 파일만 격리된다.
Work = Callable[[Sequence[PipelineFile]], Iterable[tuple[PipelineFile, "Outcome | Exception"]]]


def in_threads(
    fn: Callable[[PipelineFile], Outcome],
    files: Sequence[PipelineFile],
    *,
    threads: int,
) -> Iterator[tuple[PipelineFile, Outcome | Exception]]:
    """I/O 를 병렬로 돌린다.

    ⚠️ `fn` 은 **DB 를 건드리면 안 된다.** 연결과 커서는 스레드 안전하지 않고,
    여기서 깨지면 「가끔 이상한 행이 나온다」로 나타나 원인을 찾기 어렵다.
    DB 쓰기는 이 함수가 끝난 뒤 메인 스레드에서 직렬로 한다.

    예외를 밖으로 던지지 않고 «값으로» 돌려준다. 한 파일이 실패했다고 나머지
    499건의 결과를 버릴 이유가 없다.
    """
    if threads <= 1 or len(files) <= 1:
        for file in files:
            yield file, _guard(fn, file)
        return

    with ThreadPoolExecutor(max_workers=min(threads, len(files))) as pool:
        yield from zip(files, pool.map(lambda f: _guard(fn, f), files), strict=True)


def _guard(fn: Callable[[PipelineFile], Outcome], file: PipelineFile) -> Outcome | Exception:
    try:
        return fn(file)
    except Exception as exc:  # noqa: BLE001 — 값으로 돌려주는 것이 의도다
        return exc


def run_stage(
    stage: Stage,
    repo: Any,
    work: Work,
    *,
    run_ref: str,
    chunk_size: int,
    stale_claim_minutes: int,
    max_attempt_count: int,
    connection_id: int | None = None,
    limit: int | None = None,
    batch: Sequence[PipelineFile] | None = None,
) -> StageResult:
    """단계 하나를 한 번 돌린다. **다음 단계를 호출하지 않는다.**

    연결은 코드가 아니라 DB 의 `status` 안에 있다. 이 함수가 끝나면 파일들은
    다음 단계의 대기열에 «이미» 있다 — 누가 언제 집어가든 상관없다.

    `batch` 를 직접 넘기면 선점·조회를 건너뛴다. 폴링 단계가 그 경우다 —
    「콜백 온 것 먼저, 안 온 것은 백오프 지난 것만」이라는 고유한 선정 규칙이
    있어서 평범한 상태 조회로는 표현되지 않는다.
    """
    size = limit if limit is not None else chunk_size

    if batch is None:
        if stage.claims:
            batch = repo.claim(
                status=stage.consumes,
                limit=size,
                run_ref=run_ref,
                stale_minutes=stale_claim_minutes,
                connection_id=connection_id,
            )
        else:
            batch = repo.select(status=stage.consumes, limit=size, connection_id=connection_id)

    result = StageResult(stage=stage.name, claimed=len(batch))
    if not batch:
        return result

    for file, outcome in work(batch):
        try:
            _apply(stage, repo, file, outcome, result, run_ref, max_attempt_count)
        except Exception:
            #: 반영 자체가 깨졌다면 그 파일의 트랜잭션만 되돌리고 런을 세운다.
            #: 조용히 넘어가면 상태와 리니지가 갈라진 채로 남는다.
            repo.rollback()
            raise
    return result


def _apply(
    stage: Stage,
    repo: Any,
    file: PipelineFile,
    outcome: Outcome | Exception,
    result: StageResult,
    run_ref: str,
    max_attempt_count: int,
) -> None:
    # ── 일시적 — 실패가 «아니다» (ADR 0011) ──────────────────────────
    # 429(바쁘다)와 연결 거부(없다)가 여기로 온다. 둘 다 「지금은 안 된다」이지
    # 「고장」이 아니므로 `attempt_count` 를 올리지 않는다.
    #
    # 이 분기가 429 만 잡고 있으면, 컨테이너 교체가 90초만 걸려도
    # (센서 30초 × 재시도 한계 3회) 그 배치가 영구 FAILED 로 격리된다.
    if isinstance(outcome, Transient):
        #: 선점을 놓아 다음 런이 집어갈 수 있게 한다.
        repo.release(file.file_id)
        repo.commit()
        result.skipped += 1
        #: 사유를 «그대로» 싣는다. 「과부하」로 고정해 두면 실제로는 컴포넌트가
        #: 죽어 있는데 로그에는 바빴던 것으로 남는다 — 둘은 다른 사건이다.
        result.note = f"{outcome} — 다음 주기 재시도"
        return

    # ── 실패 — 파일 단위로 격리한다 ──────────────────────────────────
    if isinstance(outcome, Exception):
        message = f"{type(outcome).__name__}: {outcome}"
        isolated = repo.fail(file.file_id, error=message, max_attempt_count=max_attempt_count)
        if isolated:
            repo.record(
                FileEvent(
                    file_id=file.file_id,
                    step=stage.step,
                    status=EventStatus.FAILED,
                    error=message,
                    dagster_run_ref=run_ref,
                )
            )
        repo.commit()
        result.failed += 1
        return

    # ── 아직 안 끝났다 — 전이하지 않고 컬럼만 갱신 ───────────────────
    if outcome.hold:
        repo.touch(file.file_id, **outcome.fields)
        repo.commit()
        result.skipped += 1
        return

    # ── 전진 ─────────────────────────────────────────────────────────
    # complete 와 record 가 «같은 트랜잭션»이어야 한다. 나뉘면 상태는 넘어갔는데
    # 리니지에 그 단계가 없는 행이 생긴다.
    #
    # `complete()` 가 `attempt_count` 를 0 으로 되돌린다 (ADR 0011 §3) —
    # 재시도 한계는 「이 단계에서 연속 몇 번」이지 「평생 몇 번」이 아니다.
    repo.complete(file.file_id, status=stage.produces, **outcome.fields)
    repo.record(
        FileEvent(
            file_id=file.file_id,
            step=stage.step,
            status=outcome.event_status,
            input_uri=outcome.input_uri,
            output_uri=outcome.output_uri,
            external_job_ref=outcome.external_job_ref,
            component_version=outcome.component_version,
            policy_version=outcome.policy_version,
            dagster_run_ref=run_ref,
        )
    )
    repo.commit()
    result.succeeded += 1


__all__ = ["Outcome", "Work", "in_threads", "run_stage"]

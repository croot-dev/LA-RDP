"""① discover — `job_file` → `pipeline_file`.

**파일을 열지 않는다.** `size_bytes` 도 스캔이 잡아 둔 값을 그대로 옮길 뿐,
실제 내용을 읽는 건 ingest 다.

이 단계만 `run_stage` 를 쓰지 않는다. 나머지 일곱은 「상태 X 의 파일을 집어
상태 Y 로 보낸다」인데, 여기는 «행을 만드는» 단계라 소비하는 것이 상태가 아니라
`job_file.registered_at IS NULL` 이다.

선점 컬럼도 쓰지 않는다. DB 안에서만 움직여 chunk 하나가 초 단위로 끝나므로
트랜잭션 잠금만으로 충분하다.
"""

from __future__ import annotations

from ..state import EventStatus, FileEvent, StageResult, Step
from .context import Context


def discover(ctx: Context, *, job_id: int | None = None, limit: int | None = None) -> StageResult:
    """등록 대기열을 한 chunk 소비한다.

    `job_id` 를 주면 그 Job 만 본다 — Job 생성 직후의 즉시 트리거가 그 경로다.
    주지 않으면 전체를 훑는다(센서·백업 크론).
    """
    size = limit if limit is not None else ctx.settings.chunk_size
    entries = ctx.repo.claim_job_files(limit=size, job_id=job_id)

    result = StageResult(stage="discover", claimed=len(entries))
    if not entries:
        return result

    for entry in entries:
        file_id = ctx.repo.register(entry)
        if file_id is None:
            #: `uq_pipeline_file_identity` 에 걸렸다 — 이미 처리된 파일이다.
            #: 실패가 아니다. 같은 파일을 두 Job 에 담는 것을 아직 지원하지
            #: 않는 동안은 이것이 정상 경로다.
            result.skipped += 1
            continue

        #: 「언제 어느 Job 으로 등록됐나」가 리니지의 시작점이다.
        ctx.repo.record(
            FileEvent(
                file_id=file_id,
                step=Step.DISCOVER,
                status=EventStatus.SUCCEEDED,
                dagster_run_ref=ctx.run_ref,
                extra={"job_id": entry.job_id, "job_file_id": entry.job_file_id},
            )
        )
        result.succeeded += 1

    #: chunk 하나를 한 번에 커밋한다. `claim_job_files` 의 행 잠금이 여기서 풀린다.
    ctx.repo.commit()
    if result.skipped:
        result.note = f"이미 처리된 파일 {result.skipped}건"
    return result


__all__ = ["discover"]

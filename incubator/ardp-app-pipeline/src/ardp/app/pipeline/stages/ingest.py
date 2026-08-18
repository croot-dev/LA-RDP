"""② ingest — 소스에 직접 붙어 원본을 `ardp` 버킷에 적재한다.

런 하나가 커넥션 하나를 맡는다. 그래야 동시 세션 수가
「런 수 × 스레드 수」의 곱이 되지 않는다 — 곱이 되면 FTP 서버의 동시 접속
제한에서 터지는데, 런 수는 Dagster 가 정하고 스레드는 우리 코드가 정하므로
**아무도 전체 세션 수를 모르는 상태**가 된다.
"""

from __future__ import annotations

import tempfile

from .. import uri as uri_rules
from ..adapters import sources
from ..state import STAGE_BY_NAME, PipelineFile, StageResult
from .context import Context
from .runner import Outcome, in_threads, run_stage

#: 한 번에 읽는 크기. 수십 MB 파일을 메모리에 통째로 들지 않는다.
_READ_CHUNK = 1024 * 1024

#: 이보다 크면 디스크로 넘긴다. 작은 파일은 메모리에서 끝나 왕복이 없다.
_SPOOL_LIMIT = 8 * 1024 * 1024


class ConnectionDisabled(RuntimeError):
    """커넥션이 꺼져 있다. 「0건 수집」으로 넘어가지 않는다."""


def ingest(ctx: Context, *, connection_id: int, limit: int | None = None) -> StageResult:
    stage = STAGE_BY_NAME["ingest"]
    store = ctx.require_store()

    connection = ctx.repo.connection(connection_id)
    if connection is None:
        raise ConnectionDisabled(f"커넥션 {connection_id} 이 없다")
    if not connection.is_enabled:
        raise ConnectionDisabled(f"커넥션 {connection.name} 이 비활성이다")

    reader = sources.open_source(connection.source_type, connection.config)

    #: 런이 커넥션 하나를 맡으므로 이 값이 곧 동시 세션 수다.
    threads = sources.max_concurrency(connection.config, ctx.settings.worker_threads)

    def fetch(file: PipelineFile) -> Outcome:
        """**DB 를 건드리지 않는다.** 스레드에서 도는 코드다."""
        size = 0
        path = sources.path_of(file.source_uri)

        with tempfile.SpooledTemporaryFile(max_size=_SPOOL_LIMIT) as buffer:
            with reader.open(path) as handle:
                while chunk := handle.read(_READ_CHUNK):
                    size += len(chunk)
                    buffer.write(chunk)

            filename = uri_rules.filename_of(file.source_uri)
            target = uri_rules.raw_uri(ctx.settings.bucket, file.job_id, file.file_id, filename)

            #: 키가 file_id 기반이라, 있으면 «이 행이 크래시 전에 이미 썼다»다.
            #: 재업로드를 건너뛴다 — 재시도 안전성이지 내용 dedup 이 아니다.
            if not store.exists(target):
                buffer.seek(0)
                store.put_stream(target, buffer)

        return Outcome(
            fields={"size_bytes": size, "raw_uri": target},
            input_uri=[file.source_uri],
            output_uri=[target],
        )

    return run_stage(
        stage,
        ctx.repo,
        lambda batch: in_threads(fetch, batch, threads=threads),
        run_ref=ctx.run_ref,
        chunk_size=ctx.settings.chunk_size,
        stale_claim_minutes=ctx.settings.stale_claim_minutes,
        max_attempt_count=ctx.settings.max_attempt_count,
        connection_id=connection_id,
        limit=limit,
    )


__all__ = ["ConnectionDisabled", "ingest"]

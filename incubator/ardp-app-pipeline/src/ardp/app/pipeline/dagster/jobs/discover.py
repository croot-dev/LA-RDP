"""discover — job_file(미등록) → pipeline_file(DISCOVERED)."""

#: ⚠️ `from __future__ import annotations` 를 «쓰지 않는다» — op 의 `context`
#: 파라미터 타입힌트를 Dagster 가 런타임에 읽는다. `dagster/jobs/` 의 모든
#: 파일이 이 예외를 따른다.

from dagster import OpExecutionContext, job, op

from ...stages import discover
from ..session import _report, _session


@op
def discover_op(context: OpExecutionContext) -> None:
    with _session(context.run_id) as ctx:
        _report(context, discover(ctx))


@job(tags={"ardp/stage": "discover"})
def discover_job() -> None:
    discover_op()


__all__ = ["discover_job", "discover_op"]

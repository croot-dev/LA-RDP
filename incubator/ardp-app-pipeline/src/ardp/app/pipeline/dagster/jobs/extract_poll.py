"""extract_poll — EXTRACT_SUBMITTED → EXTRACTED. 벌크 조회, 실제 전이 담당."""

#: ⚠️ `from __future__ import annotations` 를 «쓰지 않는다» — `dagster/jobs/__init__.py` 참고.

from dagster import OpExecutionContext, job, op

from ...stages import poll
from ..session import _report, _session


@op
def extract_poll_op(context: OpExecutionContext) -> None:
    with _session(context.run_id) as ctx:
        _report(context, poll(ctx, component="extract"))


@job(tags={"ardp/stage": "extract_poll"})
def extract_poll_job() -> None:
    extract_poll_op()


__all__ = ["extract_poll_job", "extract_poll_op"]

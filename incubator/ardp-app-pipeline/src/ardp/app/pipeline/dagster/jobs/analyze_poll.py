"""analyze_poll — ANALYZE_SUBMITTED → ANALYZED. 벌크 조회, 실제 전이 담당."""

#: ⚠️ `from __future__ import annotations` 를 «쓰지 않는다» — `dagster/jobs/__init__.py` 참고.

from dagster import OpExecutionContext, job, op

from ...stages import poll
from ..session import _report, _session


@op
def analyze_poll_op(context: OpExecutionContext) -> None:
    with _session(context.run_id) as ctx:
        _report(context, poll(ctx, component="analyze"))


@job(tags={"ardp/stage": "analyze_poll"})
def analyze_poll_job() -> None:
    analyze_poll_op()


__all__ = ["analyze_poll_job", "analyze_poll_op"]

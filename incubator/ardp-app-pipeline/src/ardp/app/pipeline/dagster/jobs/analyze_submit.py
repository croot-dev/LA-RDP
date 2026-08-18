"""analyze_submit — EXTRACTED → ANALYZE_SUBMITTED. 외주에 제출, 처리 완료는 기다리지 않는다."""

#: ⚠️ `from __future__ import annotations` 를 «쓰지 않는다» — `dagster/jobs/__init__.py` 참고.

from dagster import OpExecutionContext, job, op

from ...stages import submit
from ..session import _report, _session


@op
def analyze_submit_op(context: OpExecutionContext) -> None:
    with _session(context.run_id) as ctx:
        _report(context, submit(ctx, component="analyze"))


@job(tags={"ardp/stage": "analyze_submit"})
def analyze_submit_job() -> None:
    analyze_submit_op()


__all__ = ["analyze_submit_job", "analyze_submit_op"]

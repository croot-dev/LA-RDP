"""finalize — Job 단위. 파일 전부 ANALYZED/FAILED 인 Job을 번들로 묶어 배포한다."""

#: ⚠️ `from __future__ import annotations` 를 «쓰지 않는다» — `dagster/jobs/__init__.py` 참고.

from dagster import OpExecutionContext, job, op

from ...stages import finalize
from ..session import _report, _session


@op
def finalize_op(context: OpExecutionContext) -> None:
    with _session(context.run_id) as ctx:
        for result in finalize(ctx):
            _report(context, result)


@job(tags={"ardp/stage": "finalize"})
def finalize_job() -> None:
    finalize_op()


__all__ = ["finalize_job", "finalize_op"]

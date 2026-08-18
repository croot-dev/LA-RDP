"""extract_submit — INGESTED → EXTRACT_SUBMITTED. 외주에 제출, 처리 완료는 기다리지 않는다."""

#: ⚠️ `from __future__ import annotations` 를 «쓰지 않는다» — `dagster/jobs/__init__.py` 참고.

from dagster import OpExecutionContext, job, op

from ...stages import submit
from ..session import _report, _session


@op
def extract_submit_op(context: OpExecutionContext) -> None:
    with _session(context.run_id) as ctx:
        _report(context, submit(ctx, component="extract"))


@job(tags={"ardp/stage": "extract_submit"})
def extract_submit_job() -> None:
    extract_submit_op()


__all__ = ["extract_submit_job", "extract_submit_op"]

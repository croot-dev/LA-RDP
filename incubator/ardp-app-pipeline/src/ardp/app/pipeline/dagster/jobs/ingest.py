"""ingest — DISCOVERED → INGESTED. 원본을 `ardp` 버킷에 적재한다."""

#: ⚠️ `from __future__ import annotations` 를 «쓰지 않는다» — `dagster/jobs/__init__.py` 참고.

from dagster import OpExecutionContext, job, op

from ...stages import ingest
from ..session import _report, _session


@op(config_schema={"connection_id": int})
def ingest_op(context: OpExecutionContext) -> None:
    with _session(context.run_id) as ctx:
        _report(context, ingest(ctx, connection_id=context.op_config["connection_id"]))


@job(tags={"ardp/stage": "ingest"})
def ingest_job() -> None:
    ingest_op()


__all__ = ["ingest_job", "ingest_op"]

"""세션 조립 — op·센서가 공유하는 것 하나.

「진입점이 조립한다」가 이 리포의 규칙이다. 단계 함수는 `Context` 를 받기만
하므로 테스트에서 갈아 끼울 수 있다.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from dagster import OpExecutionContext

from ..adapters.repository import Repository, connect
from ..adapters.storage import ObjectStore
from ..settings import DatabaseSettings, PipelineSettings, S3Settings
from ..stages import Context


@contextmanager
def _session(run_ref: str) -> Iterator[Context]:
    """단계 하나가 쓰는 연결. 런이 끝나면 닫는다."""
    with connect(DatabaseSettings().pg_dsn) as conn:
        repo = Repository(conn)
        repo.require_schema()
        yield Context(
            repo=repo,
            settings=PipelineSettings(),
            run_ref=run_ref,
            store=ObjectStore(S3Settings()),
        )


def _report(context: OpExecutionContext, result: object) -> None:
    context.log.info(str(result))


__all__ = ["_report", "_session"]

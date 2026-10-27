"""배치 중 첫 429 에서 멈춘다 — 남은 건은 보내지 않고 같은 지연으로 선점만 푼다 (설계 0008 R2).

바쁜 컴포넌트에 200건을 다 두드려 429 를 200번 받지 않는다. 지연은 Retry-After 가 있으면
그것, 없으면 설정의 백오프 기본값이다. 첫 건만 실제로 보냈는지 클라이언트가 센다.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from ardp_handler.adapters.component import Overloaded
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import external
from ardp_handler.stages.table import stage_of
from ardp_handler.state import Run, RunStatus


def _runs(n: int) -> list[Run]:
    return [
        Run(
            run_id=f"r{i}",
            job_id=1,
            module_id=2,
            status=RunStatus.REQUESTED,
            run_type="1-file",
            input_uri=f"s3://ardp/job/1/2/x/{i}.pdf",
            component_id=2,
            component_nm="ardp-extractor",
            module_nm="main",
        )
        for i in range(n)
    ]


@pytest.mark.parametrize(("retry_after", "expected"), [(7.0, 7.0), (None, 30.0)])
def test_the_first_429_stops_the_rest_of_the_batch(monkeypatch, retry_after, expected) -> None:
    calls: list[str] = []

    def execute(request, **_):
        calls.append(request.output_uri)
        raise Overloaded(retry_after)

    monkeypatch.setattr(external, "_parameters", lambda *_: {})
    repo = SimpleNamespace(held_run_ids=lambda _: set(), not_requested=lambda _: set())
    settings = OrchestratorSettings(
        pg_dsn="postgresql://unused",
        handler_callback_url="http://handler-api:3071",
        callback_secret="s",
        retry_backoff_base_seconds=30,
        _env_file=None,
    )
    stage = stage_of("ardp-extractor", "main")
    work = external._sender(repo, SimpleNamespace(execute=execute), settings, stage, None)

    outcomes = list(work(_runs(4)))

    assert len(calls) == 1, "첫 429 뒤에도 보냈다"
    assert all(isinstance(exc, Overloaded) for _, exc in outcomes)
    assert [exc.delay_seconds for _, exc in outcomes] == [expected] * 4

"""**교체 중의 연결 거부는 「고장」이 아니라 「지금 없다」다** (ADR 0011).

이 파일이 지키는 것은 하나다 — 컴포넌트를 갈아끼우는 동안 **파일이 죽지 않는 것.**

지키지 않으면 이렇게 된다:

    컨테이너 교체 (~30초 연결 거부)
      → ComponentUnreachable
      → 실패로 세면 attempt_count += 1
      → 센서가 30초마다 재시도 → 3회면 max_attempt_count
      → status = FAILED. 영구 격리. 파일에는 아무 잘못이 없는데도.

**「연결이 안 된다」와 「연결됐는데 500 을 받았다」는 다른 사건이다.**
앞엣것은 「지금 없다」, 뒤엣것은 「있는데 깨졌다」. 무중단은 앞엣것에만 걸려 있다.
그래서 아래 두 테스트는 «짝»이다 — 하나만 있으면 다음 사람이 「전부 재시도」로
넓혀 버리고, 그러면 진짜 고장도 영원히 재시도된다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx
import pytest
from ardp.app.orchestrator.adapters.component import (
    ComponentUnreachable,
    Overloaded,
    Transient,
)
from ardp.app.orchestrator.stages.runner import Outcome, run_stage
from ardp.app.orchestrator.stages.table import STAGE_BY_NAME
from ardp.app.orchestrator.state import PipelineFile, Status

STAGE = STAGE_BY_NAME["ingest"]


def make_file(file_id: int) -> PipelineFile:
    return PipelineFile(
        file_id=file_id,
        job_id=7,
        connection_id=3,
        source="ftp-dev",
        source_uri=f"ftp://ftp-dev/data/{file_id}.pdf",
        status=Status.DISCOVERED,
    )


@dataclass
class FakeRepo:
    """호출 순서를 그대로 기록한다. **순서가 곧 프로토콜이다.**"""

    files: list[PipelineFile] = field(default_factory=list)
    log: list[str] = field(default_factory=list)

    def claim(self, *, status, limit, run_ref, stale_minutes, connection_id=None):
        self.log.append("claim")
        self.log.append("commit")  # claim 은 «스스로» 커밋한다
        return self.files[:limit]

    def select(self, *, status, limit, connection_id=None):
        self.log.append("select")
        return self.files[:limit]

    def complete(self, file_id, *, status, **fields):
        self.log.append(f"complete:{file_id}")

    def record(self, event):
        self.log.append(f"record:{event.file_id}:{event.status.value}")

    def fail(self, file_id, *, error, max_attempt_count):
        self.log.append(f"fail:{file_id}")
        return True

    def touch(self, file_id, **fields):
        self.log.append(f"touch:{file_id}")

    def release(self, file_id):
        self.log.append(f"release:{file_id}")

    def commit(self):
        self.log.append("commit")

    def rollback(self):
        self.log.append("rollback")


def run(repo: FakeRepo, outcome):
    return run_stage(
        STAGE,
        repo,
        lambda batch: [(f, outcome) for f in batch],
        run_ref="r-test",
        chunk_size=10,
        stale_claim_minutes=30,
        max_attempt_count=3,
    )


# ── 일시적 — 재시도 횟수를 올리지 않는다 ─────────────────────────────


@pytest.mark.parametrize(
    "transient",
    [
        ComponentUnreachable("connection refused"),  # ← 교체 중
        ComponentUnreachable("ReadTimeout"),  # ← 느린 응답
        Overloaded(retry_after=5.0),  # ← 백프레셔
    ],
    ids=["연결거부", "타임아웃", "429"],
)
def test_transient_releases_instead_of_failing(transient: Transient) -> None:
    """**셋 다 「지금은 안 된다」이지 「고장」이 아니다.**

    `Overloaded` 만 이 취급을 받던 때가 있었다. 「컴포넌트가 잠깐 바빴을 뿐」과
    「컴포넌트가 잠깐 재시작 중일 뿐」은 같은 종류의 사건이므로 형제로 묶었다.
    """
    repo = FakeRepo(files=[make_file(1)])
    result = run(repo, transient)

    assert "release:1" in repo.log, "선점을 놓아야 다음 주기가 집어간다"
    assert "fail:1" not in repo.log, (
        "일시적 신호를 실패로 셌다 — attempt_count 가 올라가고 3회면 영구 FAILED 다"
    )
    assert result.skipped == 1 and result.failed == 0


def test_the_note_says_which_transient_it_was() -> None:
    """사유를 「과부하」로 고정하면 **컴포넌트가 죽어 있는데 로그에는 바빴던 것으로 남는다.**"""
    repo = FakeRepo(files=[make_file(1)])
    result = run(repo, ComponentUnreachable("connection refused"))
    assert "connection refused" in result.note


# ── 진짜 고장 — 여전히 실패다 ────────────────────────────────────────


def test_a_component_5xx_is_still_a_failure() -> None:
    """**짝이 되는 테스트.** 이것이 없으면 다음 사람이 「전부 재시도」로 넓힌다.

    5xx 는 「있는데 깨졌다」다. 재시도 횟수를 안 올리면 진짜 고장이
    영원히 재시도되고, 그 파일은 끝나지도 실패하지도 않는다.
    """
    request = httpx.Request("POST", "http://extractor/jobs")
    response = httpx.Response(500, request=request)
    error = httpx.HTTPStatusError("500", request=request, response=response)

    repo = FakeRepo(files=[make_file(1)])
    result = run(repo, error)

    assert "fail:1" in repo.log
    assert "release:1" not in repo.log
    assert result.failed == 1 and result.skipped == 0


def test_a_component_4xx_is_still_a_failure() -> None:
    """요청이 틀렸다. 재시도해도 같다."""
    request = httpx.Request("POST", "http://extractor/jobs")
    response = httpx.Response(400, request=request)
    error = httpx.HTTPStatusError("400", request=request, response=response)

    repo = FakeRepo(files=[make_file(1)])
    assert run(repo, error).failed == 1
    assert "fail:1" in repo.log


# ── 전진 — 커밋 시점이 설계의 전부다 ─────────────────────────────────


def test_advancing_commits_per_file() -> None:
    """전이와 리니지가 **같은 트랜잭션**이어야 한다.

    나뉘면 상태는 넘어갔는데 리니지에 그 단계가 없는 행이 생긴다.
    """
    repo = FakeRepo(files=[make_file(1)])
    result = run(repo, Outcome())

    assert repo.log == [
        "claim",
        "commit",
        "complete:1",
        "record:1:SUCCEEDED",
        "commit",
    ]
    assert result.succeeded == 1


def test_the_batch_is_not_empty() -> None:
    """**빈 집합 위에서 통과하는 검사는 통과가 아니다.**

    위 테스트들이 「아무 파일도 안 집었다」로 조용히 통과하지 않는지 본다.
    이 리포에서 실제로 두 번 있었던 사고다.
    """
    repo = FakeRepo(files=[make_file(1), make_file(2)])
    assert run(repo, Outcome()).claimed == 2

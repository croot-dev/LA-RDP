"""선점 프로토콜.

**커밋 시점이 이 설계의 전부다.** 잠금을 처리 내내 쥐고 있으면 490번째에서
죽었을 때 앞의 489건이 전부 롤백되고, 스토리지에는 올라가 있는데 DB 는
`DISCOVERED` 라 다음 런이 489건을 소스에서 다시 받는다.

그래서 여기서 확인하는 것은 「결과가 맞는가」가 아니라 **「언제 커밋했는가」** 다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from ardp.app.pipeline.adapters.outsourced import Overloaded
from ardp.app.pipeline.stages.runner import Outcome, in_threads, run_stage
from ardp.app.pipeline.state import STAGE_BY_NAME, EventStatus, PipelineFile, Status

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
    """호출 순서를 그대로 기록한다. 순서가 곧 프로토콜이다."""

    files: list[PipelineFile] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    completed: dict[int, Status] = field(default_factory=dict)

    def claim(self, *, status, limit, run_ref, stale_minutes, connection_id=None):
        self.log.append("claim")
        self.log.append("commit")  # claim 은 «스스로» 커밋한다
        return self.files[:limit]

    def select(self, *, status, limit, connection_id=None):
        self.log.append("select")
        return self.files[:limit]

    def complete(self, file_id, *, status, **fields):
        self.log.append(f"complete:{file_id}")
        self.completed[file_id] = status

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


def run(repo, work, **kw):
    return run_stage(
        STAGE,
        repo,
        work,
        run_ref="r-test",
        chunk_size=10,
        stale_claim_minutes=30,
        max_attempt_count=3,
        **kw,
    )


def test_the_claim_is_committed_before_any_work_happens() -> None:
    """**여기가 프로토콜의 핵심이다.** 선점 표시는 처리 «전에» 커밋되어 있어야 한다.

    그래야 8분짜리 처리 동안 DB 잠금이 걸려 있지 않고, 화면도 「대기 3」이
    아니라 「수집중 3」을 보여줄 수 있다.
    """
    repo = FakeRepo(files=[make_file(1)])
    seen: list[str] = []

    def work(batch):
        seen.extend(repo.log)  # 일이 시작되는 «시점»의 로그를 찍는다
        for file in batch:
            yield file, Outcome(fields={"tag": "a" * 64})

    run(repo, work)
    assert seen == ["claim", "commit"], "처리 전에 선점이 커밋되지 않았다"


def test_each_file_commits_on_its_own() -> None:
    """490번째에서 죽어도 앞의 489건은 남아야 한다."""
    repo = FakeRepo(files=[make_file(i) for i in (1, 2, 3)])

    def work(batch):
        for file in batch:
            yield file, Outcome(fields={"tag": "a" * 64})

    result = run(repo, work)

    assert result.succeeded == 3
    # claim·commit 뒤로 파일마다 complete → record → commit 이 반복된다
    assert repo.log[2:] == [
        "complete:1",
        "record:1:SUCCEEDED",
        "commit",
        "complete:2",
        "record:2:SUCCEEDED",
        "commit",
        "complete:3",
        "record:3:SUCCEEDED",
        "commit",
    ]


def test_a_failing_file_does_not_take_the_others_down() -> None:
    """파일 단위로 격리된다 — 실패 하나가 나머지 결과를 버릴 이유가 없다."""
    repo = FakeRepo(files=[make_file(i) for i in (1, 2, 3)])

    def work(batch):
        for file in batch:
            if file.file_id == 2:
                yield file, RuntimeError("소스가 없다")
            else:
                yield file, Outcome()

    result = run(repo, work)

    assert (result.succeeded, result.failed) == (2, 1)
    assert "fail:2" in repo.log
    assert "record:2:FAILED" in repo.log
    assert repo.completed.keys() == {1, 3}


def test_backpressure_is_not_a_failure() -> None:
    """429 를 평범한 에러로 다루면 3회 만에 FAILED 로 격리된다 — 외주가 잠깐 바빴을 뿐인데.

    **«안전망».** 선점만 놓고 다음 주기에 다시 집어간다.
    """
    repo = FakeRepo(files=[make_file(1)])

    def work(batch):
        for file in batch:
            yield file, Overloaded(retry_after=30)

    result = run(repo, work)

    assert (result.succeeded, result.failed, result.skipped) == (0, 0, 1)
    assert "release:1" in repo.log
    assert not any(entry.startswith("fail:") for entry in repo.log), "재시도 횟수를 올렸다"


def test_holding_updates_columns_without_transitioning() -> None:
    """폴링에서 아직 `running` 인 건 — 백오프만 찍고 상태는 그대로 둔다."""
    repo = FakeRepo(files=[make_file(1)])

    def work(batch):
        for file in batch:
            yield file, Outcome(fields={"extract_polled_at": None}, hold=True)

    result = run(repo, work)

    assert (result.succeeded, result.skipped) == (0, 1)
    assert "touch:1" in repo.log
    assert not repo.completed, "전이하면 안 되는 건이 전이했다"


def test_a_submission_is_recorded_as_started_not_succeeded() -> None:
    """제출은 단계의 «시작»이다. SUCCEEDED 는 폴링이 남긴다."""
    repo = FakeRepo(files=[make_file(1)])

    def work(batch):
        for file in batch:
            yield file, Outcome(event_status=EventStatus.STARTED, external_job_ref="ext-1")

    run(repo, work)
    assert "record:1:STARTED" in repo.log


def test_an_empty_queue_does_no_work() -> None:
    repo = FakeRepo(files=[])
    result = run(repo, lambda batch: iter(()))
    assert (result.claimed, result.succeeded) == (0, 0)


def test_a_broken_write_stops_the_run_after_rolling_back() -> None:
    """반영이 깨졌는데 조용히 넘어가면 상태와 리니지가 갈라진 채로 남는다."""
    repo = FakeRepo(files=[make_file(1)])

    def explode(file_id, *, status, **fields):
        raise RuntimeError("DB 가 끊겼다")

    repo.complete = explode  # type: ignore[method-assign]

    with pytest.raises(RuntimeError, match="DB 가 끊겼다"):
        run(repo, lambda batch: ((f, Outcome()) for f in batch))
    assert repo.log[-1] == "rollback"


# ── 스레드 ───────────────────────────────────────────────────────────


def test_threaded_work_returns_errors_as_values() -> None:
    """한 파일이 실패했다고 나머지 499건의 결과를 버릴 이유가 없다."""
    files = [make_file(i) for i in range(1, 6)]

    def fetch(file: PipelineFile) -> Outcome:
        if file.file_id == 3:
            raise OSError("읽을 수 없다")
        return Outcome(fields={"tag": str(file.file_id) * 64})

    results = {file.file_id: outcome for file, outcome in in_threads(fetch, files, threads=4)}

    assert isinstance(results[3], OSError)
    assert all(isinstance(results[i], Outcome) for i in (1, 2, 4, 5))


def test_threaded_results_stay_paired_with_their_file() -> None:
    """순서가 어긋나면 A 의 결과가 B 의 행에 들어간다 — 조용히 틀린다."""
    files = [make_file(i) for i in range(1, 21)]

    def fetch(file: PipelineFile) -> Outcome:
        return Outcome(fields={"tag": str(file.file_id)})

    for file, outcome in in_threads(fetch, files, threads=8):
        assert isinstance(outcome, Outcome)
        assert outcome.fields["tag"] == str(file.file_id)

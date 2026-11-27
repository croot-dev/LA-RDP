"""디스패처와 워커. 상한이 실제로 걸리는지 본다.

백그라운드 루프를 띄우고 sleep 으로 기다리지 않는다. `tick_once()` 를
필요한 횟수만큼 부르고 DB 를 조회한다. 몇 번 만에 끝나는지가 곧 이
컴포넌트의 계약이고, sleep 으로 재는 테스트는 느린 기계에서 흔들린다.
"""

import asyncio
import contextlib
import json
import os
import socket
import time
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import boto3
import httpx
import pytest
from moto import mock_aws
from pydantic import BaseModel, ConfigDict

from src.config import Settings
from src.drivers.base import ConnectionInfo, SinkFactory
from src.drivers.jira.driver import JiraDriver
from src.enums import CollectErrorCode, ItemStatus
from src.errors import CollectFailure
from src.repositories.collect_runs import CollectRunRepository
from src.services import collect as collect_service
from src.services.collect import CollectRunner

#: moto 는 기본적으로 실제 AWS 엔드포인트 패턴만 가로챈다. 임의의 호스트를
#: endpoint_url 로 주면 미리 등록해 두어야 한다.
_S3_ENDPOINT = "http://127.0.0.1:5000"
os.environ["MOTO_S3_CUSTOM_ENDPOINTS"] = _S3_ENDPOINT

_BUCKET = "ardp"

pytestmark = pytest.mark.asyncio


# ── 도구 ────────────────────────────────────────────────────────────
def _settings(postgres_dsn: str, tmp_path: Path, **overrides: object) -> Settings:
    """이 테스트가 쓰는 설정. 상한은 테스트마다 명시한다.

    `collect_temp_dir` 을 따로 잡는 이유가 있다. `ftp_server` 픽스처가 같은
    `tmp_path` 아래 `ftp/` 를 만들어 두므로, `tmp_path` 자체를 쓰면 전송 중인
    임시 파일이 원천 디렉터리에 섞인다.
    """
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    values: dict[str, object] = {
        "pg_dsn": postgres_dsn,
        "s3_endpoint": _S3_ENDPOINT,
        "s3_access_key": "k",
        "s3_secret_key": "v",  # noqa: S106 (moto 가 검증하는 실제 값이 아니다)
        "s3_bucket": _BUCKET,
        "collect_temp_dir": str(work),
        "collect_max_concurrent_transfers": 8,
        "collect_max_transfers_per_connection": 2,
        "collect_max_retries": 2,
        "collect_retry_delay_seconds": 5,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]  # 키는 위에서 다 채운다


def _make_bucket() -> None:
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket=_BUCKET)


def _keys() -> list[str]:
    listing = boto3.client("s3", region_name="us-east-1").list_objects_v2(Bucket=_BUCKET)
    return [obj["Key"] for obj in listing.get("Contents", [])]


async def _register_connection(
    pool, *, connection_type: str = "ftp", config: dict, secret: str | None
) -> int:
    """오케스트레이터의 `ardp.orc_job_connection` 에 한 줄 넣고 `job_connection_id` 를 돌려준다."""
    async with pool.acquire() as conn:
        found: int = await conn.fetchval(
            "INSERT INTO ardp.orc_job_connection "
            "(job_id, role, connection_nm, connection_type, config, secret) "
            "VALUES (1, 'source', 'test', $1, $2::jsonb, $3) RETURNING job_connection_id",
            connection_type,
            json.dumps(config),
            secret,
        )
    return found


async def _register_ftp(pool, ftp_server, *, port: int | None = None) -> int:
    return await _register_connection(
        pool,
        config={
            "host": ftp_server.host,
            "port": port if port is not None else ftp_server.port,
            "base_path": "/",
            "username": ftp_server.user,
        },
        secret=ftp_server.password,
    )


def _files(ftp_server, count: int, *, prefix: str = "f") -> list[str]:
    """원천에 파일을 만들고 그 경로 목록을 돌려준다."""
    paths = []
    for index in range(count):
        name = f"{prefix}-{index}.csv"
        (ftp_server.root / name).write_bytes(f"id,name\n{index},kim\n".encode())
        paths.append(f"/{name}")
    return paths


async def _accept(
    repository: CollectRunRepository, job_connection_id: int, paths: list[str]
) -> list[str]:
    """경로마다 run 하나를 접수한다. 오케스트레이터가 보내는 것과 같은 모양이다."""
    run_ids = []
    for path in paths:
        run_id = str(uuid4())
        outcome = await repository.accept(
            run_id=run_id,
            job_connection_id=job_connection_id,
            source_path=path,
            output_prefix=f"s3://{_BUCKET}/job/1/3/{run_id}/",
            callback_url=f"http://orchestrator.test/callback/{run_id}?t=x",
        )
        assert outcome == "queued", "접수가 실제로 됐는지부터 본다"
        run_ids.append(run_id)
    return run_ids


async def _rows(pool) -> list[dict]:
    """run 의 현재 상태. DB 의 `now()` 를 같이 실어 온다.

    `next_attempt_at` 은 Postgres 의 시계로 찍힌 값이라 파이썬의
    `datetime.now(UTC)` 와 비교하면 안 된다. 미래인지 여부는 같은 시계로만 물을 수 있다.
    """
    async with pool.acquire() as conn:
        found = await conn.fetch(
            "SELECT run_id::text AS run_id, status, retry_count, error_code, claimed_by, "
            "claimed_at, next_attempt_at, output_uri, size_bytes, outputs, extra, now() AS db_now "
            "FROM ardp.con_collect_runs ORDER BY created_at, run_id"
        )
    rows = [dict(row) for row in found]
    for row in rows:
        # jsonb 는 asyncpg 가 문자열로 돌려준다. 파이썬 값으로 바꿔야 단언이 쉽다.
        row["outputs"] = json.loads(row["outputs"]) if row["outputs"] else None
        row["extra"] = json.loads(row["extra"]) if row["extra"] else None
    return rows


async def _make_claimable_now(pool) -> None:
    """재시도 대기를 시간 대신 값으로 지운다.

    `now()` 로 맞추지 않고 한 시간을 뺀다. 로컬 Postgres 가 실행되는 가상 머신의
    시스템 시계는 뒤로 돌아가는 일이 있다.
    """
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE ardp.con_collect_runs SET next_attempt_at = now() - interval '1 hour'"
        )


async def _backdate_claim(pool, run_id: str, *, minutes: int) -> datetime:
    """갱신이 멈춘 상태를 만든다. 시각은 DB 가 기록한다."""
    async with pool.acquire() as conn:
        moved: datetime = await conn.fetchval(
            "UPDATE ardp.con_collect_runs SET claimed_at = now() - make_interval(mins => $2) "
            "WHERE run_id = $1::uuid RETURNING claimed_at",
            run_id,
            minutes,
        )
    return moved


def _closed_port() -> int:
    """아무도 안 듣는 포트. 붙으면 곧바로 거절당한다."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


async def _repoint_to(pool, job_connection_id: int, port: int) -> None:
    """죽어 있던 원천이 살아난 상황. 사본의 포트만 바꾼다. 테스트에서만 하는 일이다."""
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE ardp.orc_job_connection "
            "SET config = jsonb_set(config, '{port}', to_jsonb($2::int)) "
            "WHERE job_connection_id = $1",
            job_connection_id,
            port,
        )


class _AnyConfig(BaseModel):
    """가짜 드라이버의 설정. 무엇이 들어와도 통과시킨다."""

    model_config = ConfigDict(extra="allow")


class _ScriptedDriver:
    """접속을 몇 번 열었는지 세는 가짜 드라이버다. 세션 역할도 자기가 한다.

    실제 원천으로는 세션이 죽는 순간을 만들 수 없다. 여기서는 그
    결과(`CollectFailure`)만 그대로 재현한다.
    """

    connection_type = "ftp"
    label = "가짜"
    config_model: type[BaseModel] = _AnyConfig

    def __init__(self, failures: list[CollectFailure | None]) -> None:
        #: copy_all 호출 순서대로 무엇을 낼지 정한다. 목록을 넘어가면 성공한다.
        self._failures = failures
        self.opens = 0
        self.copies = 0
        self.started = asyncio.Event()
        #: 세워 두면 전송이 여기서 멈춘다. 종료 처리를 볼 때 쓴다.
        self.release: asyncio.Event | None = None

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        return ConnectionInfo(primary="fake.test:21", secondary="")

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        return source_path

    def output_name(self, source_path: str) -> str:
        return source_path.rsplit("/", 1)[-1]

    @contextlib.asynccontextmanager
    async def open_session(
        self, config: BaseModel, secret: str | None, *, timeout_seconds: int = 10
    ) -> AsyncIterator["_ScriptedDriver"]:
        self.opens += 1
        yield self

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> None:
        index = self.copies
        self.copies += 1
        self.started.set()
        if self.release is not None:
            await self.release.wait()
        async with open_sink(self.output_name(source_path), role="primary") as sink:
            failure = self._failures[index] if index < len(self._failures) else None
            if failure is not None:
                raise failure
            sink.write(f"{source_path}\n".encode())


class _MultiOutputDriver:
    """run 하나에 산출물 3개를 내는 가짜 드라이버다. `_ScriptedDriver` 는 항상 1개뿐이다.

    `primary` 를 마지막에 열어 둔다. `_drain` 이 목록의 첫 항목이 아니라 실제로
    `role == "primary"` 인 항목을 고르는지가 이 배치에서만 드러난다.
    """

    connection_type = "ftp"
    label = "가짜-다중산출물"
    config_model: type[BaseModel] = _AnyConfig

    RAW = b"{}"
    ARTIFACT = b"PNGDATA"
    PRIMARY = b"# title"

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        return ConnectionInfo(primary="fake.test:21", secondary="")

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        return source_path

    @contextlib.asynccontextmanager
    async def open_session(
        self, config: BaseModel, secret: str | None, *, timeout_seconds: int = 10
    ) -> AsyncIterator["_MultiOutputDriver"]:
        yield self

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> None:
        async with open_sink("raw/issue.json") as sink:
            sink.write(self.RAW)
        async with open_sink("files/a.png") as sink:
            sink.write(self.ARTIFACT)
        async with open_sink("issue.md", role="primary") as sink:
            sink.write(self.PRIMARY)


# ── 상한 ────────────────────────────────────────────────────────────
async def test_a_single_source_never_gets_more_workers_than_the_per_connection_limit(
    pool, ftp_server, postgres_dsn, tmp_path
):
    """전역 상한이 8 이어도 원천 하나에는 2개까지만 붙는다.

    이것이 없으면 파일 10만 개가 전부 같은 FTP 로 몰린다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_ftp(pool, ftp_server)
        # 할 일이 상한보다 넉넉히 있어야 한다. 2개뿐이면 워커가 2개인
        # 이유가 상한인지 할 일의 개수인지 갈리지 않는다.
        await _accept(repository, jc, _files(ftp_server, 6))
        assert await repository.waiting_by_connection() == {jc: 6}

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()

        # tick_once 는 워커를 띄우고 기다리지 않는다. 돌아온 직후의 개수가
        # 곧 디스패처가 내린 결정이다.
        assert len(runner._live(jc)) == 2

        await runner.wait_idle()

        rows = await _rows(pool)
        assert [row["status"] for row in rows] == [ItemStatus.SUCCEEDED] * 6
        assert len({row["claimed_by"] for row in rows}) <= 2, "상한을 넘는 워커가 붙었다"


async def test_a_second_source_gets_workers_while_the_first_is_busy(
    pool, ftp_server, postgres_dsn, tmp_path
):
    """원천 하나가 상한에 닿아도 다른 원천은 시작한다.

    첫 원천에 전역 상한(8)보다 많은 10개를 넣는다. 선점한 뒤에 세마포어로
    거는 구조라면 첫 원천이 전역 예산을 다 먹고 두 번째 원천은 0 이 된다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        busy = await _register_ftp(pool, ftp_server)
        other = await _register_ftp(pool, ftp_server)
        await _accept(repository, busy, _files(ftp_server, 10, prefix="busy"))
        await _accept(repository, other, _files(ftp_server, 4, prefix="other"))
        assert busy < other, "바쁜 원천이 먼저 배정된다. 예산을 소모하는 쪽이 앞이어야 의미가 있다"

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()

        assert len(runner._live(busy)) == 2
        assert len(runner._live(other)) == 2, "바쁜 원천이 전역 예산을 다 먹었다"

        await runner.wait_idle()
        rows = await _rows(pool)
        assert [row["status"] for row in rows] == [ItemStatus.SUCCEEDED] * 14


async def test_the_global_limit_caps_workers_across_every_source(
    pool, ftp_server, postgres_dsn, tmp_path
):
    """커넥션이 5개여도 동시 전송은 전역 상한을 안 넘는다.

    고객 원천을 지키는 것은 커넥션당 상한이고, 우리 프로세스를 지키는 것은 이 값이다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        ids = []
        for index in range(5):
            jc = await _register_ftp(pool, ftp_server)
            await _accept(repository, jc, _files(ftp_server, 2, prefix=f"s{index}"))
            ids.append(jc)
        assert len(await repository.waiting_by_connection()) == 5

        runner = CollectRunner(
            pool,
            _settings(
                postgres_dsn,
                tmp_path,
                collect_max_concurrent_transfers=3,
                collect_max_transfers_per_connection=2,
            ),
        )
        await runner.tick_once()

        live = {jc: len(runner._live(jc)) for jc in ids}
        assert sum(live.values()) == 3, f"전역 상한을 넘겼다: {live}"
        assert max(live.values()) <= 2, f"커넥션당 상한을 넘겼다: {live}"

        # 상한이 남은 커넥션을 굶기지 않는다. 주기를 더 실행하면 전부 끝난다.
        for _ in range(6):
            await runner.tick_once()
            await runner.wait_idle()
        assert [row["status"] for row in await _rows(pool)] == [ItemStatus.SUCCEEDED] * 10


# ── 전송 ────────────────────────────────────────────────────────────
async def test_every_queued_run_ends_up_transferred(pool, ftp_server, postgres_dsn, tmp_path):
    """파일 20개를 넣으면 20개가 succeeded 가 된다."""
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_ftp(pool, ftp_server)
        await _accept(repository, jc, _files(ftp_server, 20))

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()
        await runner.wait_idle()

        rows = await _rows(pool)
        assert [row["status"] for row in rows] == [ItemStatus.SUCCEEDED] * 20
        # 상태만 보면 옮겼다고 기록한 것까지밖에 알 수 없다. 실제로 올라갔는지 확인한다.
        assert len(_keys()) == 20


async def test_the_output_lands_under_the_prefix_with_the_drivers_name(
    pool, ftp_server, postgres_dsn, tmp_path
):
    """산출물은 오케스트레이터가 준 프리픽스 아래에 드라이버가 정한 이름으로 놓인다.

    FTP 는 원본 파일 이름 그대로다. 프리픽스 밖에 쓰면 오케스트레이터가 콜백을 422 로 거절한다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_ftp(pool, ftp_server)
        (run_id,) = await _accept(repository, jc, _files(ftp_server, 1, prefix="report"))

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()
        await runner.wait_idle()

        (row,) = await _rows(pool)
        assert row["output_uri"] == f"s3://{_BUCKET}/job/1/3/{run_id}/report-0.csv"
        assert _keys() == [f"job/1/3/{run_id}/report-0.csv"]


async def test_drain_picks_the_primary_output_and_sums_every_outputs_size(
    pool, postgres_dsn, tmp_path, monkeypatch
):
    """run 하나가 산출물 3개를 내면 대표는 `role="primary"` 인 것이고 크기는 합이다.

    `_ScriptedDriver` 는 언제나 산출물 1개만 내서 `_drain` 의 `next(...)` 선택과
    `sum(...)` 합산이 N 이 2 이상인 경우로 지나간 적이 없었다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_connection(pool, config={}, secret=None)
        driver = _MultiOutputDriver()
        monkeypatch.setattr(collect_service, "get_driver", lambda _type: driver)
        await _accept(repository, jc, ["/issue.json"])

        runner = CollectRunner(
            pool,
            _settings(
                postgres_dsn,
                tmp_path,
                collect_max_concurrent_transfers=1,
                collect_max_transfers_per_connection=1,
            ),
        )
        await runner.tick_once()
        await runner.wait_idle()

        (row,) = await _rows(pool)
        assert row["status"] == ItemStatus.SUCCEEDED
        assert row["output_uri"].endswith("issue.md"), "raw/issue.json 이 대표로 뽑혔다"
        expected_size = (
            len(_MultiOutputDriver.RAW)
            + len(_MultiOutputDriver.ARTIFACT)
            + len(_MultiOutputDriver.PRIMARY)
        )
        assert row["size_bytes"] == expected_size, "합이 아니라 파일 하나의 크기만 적혔다"

        outputs = row["outputs"]
        assert [o["name"] for o in outputs] == ["raw/issue.json", "files/a.png", "issue.md"]
        assert [o["role"] for o in outputs] == ["artifact", "artifact", "primary"]
        assert row["extra"]["source"] == {
            "type": "ftp",
            "connection_info": "fake.test:21",
            "path": "/issue.json",
        }, "유형과 무관한 공통 칸이 extra 에 남지 않았다"


# ── 실패 ────────────────────────────────────────────────────────────
async def test_a_temporary_failure_is_retried_and_then_reported_as_failed(
    pool, postgres_dsn, tmp_path, monkeypatch
):
    """일시적 오류를 두 번 더 시도하고, 그래도 안 되면 실패로 기록한다.

    접속은 되고 run 하나가 실패하는 상황이다. 접속 자체가 안 되는 것은
    다른 사건이고 그쪽은 재시도 예산을 쓰지 않는다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_connection(pool, config={}, secret=None)
        stalled = CollectFailure(CollectErrorCode.TIMEOUT, "원천이 응답을 멈췄다")
        driver = _ScriptedDriver([stalled] * 5)
        monkeypatch.setattr(collect_service, "get_driver", lambda _type: driver)
        await _accept(repository, jc, ["/a.csv"])

        runner = CollectRunner(
            pool,
            _settings(
                postgres_dsn,
                tmp_path,
                collect_max_concurrent_transfers=1,
                collect_max_transfers_per_connection=1,
            ),
        )

        # 최초 시도와 재시도 둘, 모두 3주기다 (collect_max_retries = 2).
        for expected_retry_count in (1, 2):
            await runner.tick_once()
            await runner.wait_idle()
            (row,) = await _rows(pool)
            assert row["status"] == ItemStatus.QUEUED
            assert row["retry_count"] == expected_retry_count
            # 곧바로 다시 선점되면 백오프가 없는 것이다.
            assert row["next_attempt_at"] > row["db_now"]
            await _make_claimable_now(pool)

        await runner.tick_once()
        await runner.wait_idle()

        (row,) = await _rows(pool)
        assert row["status"] == ItemStatus.FAILED
        assert row["error_code"] == CollectErrorCode.TIMEOUT
        assert row["retry_count"] == 2
        assert driver.copies == 3, "최초 포함 3번을 시도했어야 한다"


async def test_a_real_jira_driver_classifies_failures_through_drain(
    pool, postgres_dsn, tmp_path, monkeypatch
):
    """가짜가 아니라 실제 `JiraDriver` 로 `_drain` 을 지나야 잡히는 결함이 있었다.

    `JiraSession.copy_all` 이 자기 예외를 감싸지 않으면 `_drain` 의 `except Exception`
    가지에서 전부 `UNKNOWN` 으로 정착하고, `UNKNOWN` 은 재시도 대상이 아니라 503 이
    1회 만에 영구 실패가 된다. `_ScriptedDriver` 는 이미 분류된 `CollectFailure` 만
    낼 수 있어 이 결함을 재현하지 못한다. 실제 드라이버를 꽂아야 한다.
    """

    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"errorMessages": ["과부하"]})

    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_connection(
            pool,
            connection_type="jira",
            config={"host": "jira.test", "project": "XM", "username": "docbot"},
            secret="pw",  # noqa: S106 (MockTransport 가 검증하는 실제 값이 아니다)
        )
        settings = _settings(
            postgres_dsn,
            tmp_path,
            collect_max_concurrent_transfers=1,
            collect_max_transfers_per_connection=1,
        )
        driver = JiraDriver(transport=httpx.MockTransport(handle), settings=settings)
        monkeypatch.setattr(collect_service, "get_driver", lambda _type: driver)
        await _accept(repository, jc, ["XM-1"])

        runner = CollectRunner(pool, settings)

        await runner.tick_once()
        await runner.wait_idle()

        (row,) = await _rows(pool)
        assert row["status"] == ItemStatus.QUEUED, "SOURCE_BUSY 는 재시도 대상이다"
        assert row["retry_count"] == 1
        assert row["next_attempt_at"] > row["db_now"]


async def test_a_real_jira_driver_places_three_outputs_in_real_storage(
    pool, postgres_dsn, tmp_path, monkeypatch
):
    """진짜 `JiraDriver` 가 진짜 S3 에 산출물 여러 개를 놓는 경로는 한 번도 지난 적이 없다.

    `_drain` 의 대표 선정은 가짜 드라이버로, 진짜 드라이버는 503 분류로만 각각
    검증됐다. 여기서는 둘을 합쳐 이슈 하나가 실제로 3개의 객체로 놓이고,
    `issue.md` 의 이미지 링크가 실제로 놓은 `files/` 이름을 가리키는지까지 본다.
    """
    issue = {
        "key": "XM-7",
        "fields": {
            "summary": "로그인 실패 시 재시도 정책",
            "attachment": [
                {"id": "10001", "filename": "shot.png", "size": 5, "content": "/a/10001"},
            ],
        },
        "renderedFields": {"description": '<img src="/secure/attachment/10001/shot.png">'},
    }

    def handle(request: httpx.Request) -> httpx.Response:
        if "/rest/api/2/issue/" in request.url.path:
            return httpx.Response(200, json=issue)
        if request.url.path == "/a/10001":
            return httpx.Response(200, content=b"png!!")
        return httpx.Response(404)

    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_connection(
            pool,
            connection_type="jira",
            config={"host": "jira.test", "project": "XM", "username": "docbot"},
            secret="pw",  # noqa: S106 (MockTransport 가 검증하는 실제 값이 아니다)
        )
        settings = _settings(
            postgres_dsn,
            tmp_path,
            collect_max_concurrent_transfers=1,
            collect_max_transfers_per_connection=1,
            jira_save_raw=True,
        )
        driver = JiraDriver(transport=httpx.MockTransport(handle), settings=settings)
        monkeypatch.setattr(collect_service, "get_driver", lambda _type: driver)
        (run_id,) = await _accept(repository, jc, ["XM-7"])

        runner = CollectRunner(pool, settings)
        await runner.tick_once()
        await runner.wait_idle()

        (row,) = await _rows(pool)
        assert row["status"] == ItemStatus.SUCCEEDED
        assert row["output_uri"].endswith("issue.md")
        assert len(row["outputs"]) == 3

        prefix = f"job/1/3/{run_id}/"
        keys = sorted(key for key in _keys() if key.startswith(prefix))
        assert len(keys) == 3, f"객체 3개가 실제로 놓였는지 본다: {keys}"
        assert any(key.endswith("raw/issue.json") for key in keys)
        assert any(key.endswith("files/shot.png") for key in keys)
        assert any(key.endswith("issue.md") for key in keys)

        body = (
            boto3.client("s3", region_name="us-east-1")
            .get_object(Bucket=_BUCKET, Key=f"{prefix}issue.md")["Body"]
            .read()
            .decode()
        )
        assert "XM-7" in body
        assert "로그인 실패 시 재시도 정책" in body
        assert "files/shot.png" in body, "본문 이미지 링크가 실제로 놓은 파일 이름을 가리켜야 한다"


async def test_a_source_that_is_down_does_not_burn_the_retry_budget(
    pool, ftp_server, postgres_dsn, tmp_path
):
    """원천이 안 뜨는 동안에는 재시도 예산을 쓰지 않는다.

    접속이 안 섰다는 것은 이 run 들이 시도된 적이 없다는 뜻이다. 시도 없이
    예산을 깎으면 20초짜리 순단 하나로 그 커넥션의 대기 run 전체가 실패가 된다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_ftp(pool, ftp_server, port=_closed_port())
        await _accept(repository, jc, _files(ftp_server, 3))

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))

        # 예산을 쓴다면 collect_max_retries = 2 라 3주기 만에 전부 failed 다.
        for _ in range(3):
            await runner.tick_once()
            await runner.wait_idle()
            rows = await _rows(pool)
            assert [row["status"] for row in rows] == [ItemStatus.QUEUED] * 3
            assert {row["retry_count"] for row in rows} == {0}
            # 미루기는 한다. 그러지 않으면 죽은 원천에 폴링 주기마다 요청을 보낸다.
            assert all(row["next_attempt_at"] > row["db_now"] for row in rows)
            await _make_claimable_now(pool)

        # 원천이 살아나면 그대로 옮겨진다. 잃은 것이 없다.
        await _repoint_to(pool, jc, ftp_server.port)
        await runner.tick_once()
        await runner.wait_idle()

        rows = await _rows(pool)
        assert [row["status"] for row in rows] == [ItemStatus.SUCCEEDED] * 3


async def test_a_permanent_failure_is_not_retried(pool, ftp_server, postgres_dsn, tmp_path):
    """없는 파일을 3번 찾지 않는다."""
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_ftp(pool, ftp_server)
        # 파일을 만들지 않는다. RETR 이 550 으로 거절당한다.
        await _accept(repository, jc, ["/missing.csv"])

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()
        await runner.wait_idle()

        (row,) = await _rows(pool)
        assert row["status"] == ItemStatus.FAILED
        assert row["error_code"] == CollectErrorCode.SOURCE_NOT_FOUND
        assert row["retry_count"] == 0, "다시 해도 같은 결과인 것을 다시 했다"

        # 다음 주기에 아무도 이것을 다시 선점하지 않는다.
        await runner.tick_once()
        assert runner._live(jc) == set()
        await runner.wait_idle()
        assert (await _rows(pool))[0]["retry_count"] == 0


async def test_a_worker_survives_an_unclassified_failure(pool, ftp_server, postgres_dsn, tmp_path):
    """분류할 수 없는 실패 하나로 워커가 죽지 않는다.

    `collect_temp_dir` 이 없으면 `tmp.open("wb")` 가 `ENOENT` 를 낸다. `UNKNOWN` 은
    재시도 대상이 아니고, 워커는 그 run 을 실패로 적은 뒤 다음 run 을 계속 선점해야 한다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_ftp(pool, ftp_server)
        await _accept(repository, jc, _files(ftp_server, 2))

        runner = CollectRunner(
            pool,
            _settings(
                postgres_dsn,
                tmp_path,
                collect_temp_dir=str(tmp_path / "없는-디렉터리"),
                collect_max_concurrent_transfers=1,
                collect_max_transfers_per_connection=1,
            ),
        )
        await runner.tick_once()
        assert len(runner._live(jc)) == 1, "워커가 하나여야 죽지 않았다는 것을 확인할 수 있다"
        await runner.wait_idle()

        rows = await _rows(pool)
        assert [row["status"] for row in rows] == [ItemStatus.FAILED] * 2
        assert {row["error_code"] for row in rows} == {CollectErrorCode.UNKNOWN}


async def test_a_missing_connection_fails_the_waiting_runs(pool, postgres_dsn, tmp_path):
    """사본을 못 찾으면 대기 run 이 영원히 대기하지 않고 실패로 기록된다."""
    repository = CollectRunRepository(pool)
    await _accept(repository, 99999, ["/a.csv"])

    runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
    await runner.tick_once()
    await runner.wait_idle()

    (row,) = await _rows(pool)
    assert row["status"] == ItemStatus.FAILED
    assert row["error_code"] == CollectErrorCode.CONNECTION_NOT_FOUND


async def test_a_broken_lookup_defers_instead_of_failing(pool, postgres_dsn, tmp_path):
    """사본 표 자체를 못 읽으면 실패가 아니라 미룬다. 우리 쪽 문제라 run 은 잘못이 없다."""
    repository = CollectRunRepository(pool)
    await _accept(repository, 1, ["/a.csv"])
    async with pool.acquire() as conn:
        await conn.execute("DROP TABLE ardp.orc_job_connection")

    runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
    await runner.tick_once()
    await runner.wait_idle()

    (row,) = await _rows(pool)
    assert row["status"] == ItemStatus.QUEUED
    assert row["retry_count"] == 0
    assert row["next_attempt_at"] > row["db_now"]


# ── 세션 ────────────────────────────────────────────────────────────
async def test_a_worker_drops_a_session_that_may_have_died(
    pool, postgres_dsn, tmp_path, monkeypatch
):
    """접속에 관한 실패 뒤에는 그 세션을 버리고, 다음 주기가 새 세션으로 잇는다.

    PostgreSQL 은 sink 가 죽으면 접속을 끊고 FTP 는 계속 쓸 수 있다. 어느 쪽인지
    워커는 모르므로 묻지 않고 버린다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_connection(pool, config={}, secret=None)
        driver = _ScriptedDriver([CollectFailure(CollectErrorCode.UNREACHABLE, "접속이 끊겼다")])
        monkeypatch.setattr(collect_service, "get_driver", lambda _type: driver)
        await _accept(repository, jc, ["/a.csv", "/b.csv"])

        runner = CollectRunner(
            pool,
            _settings(
                postgres_dsn,
                tmp_path,
                collect_max_concurrent_transfers=1,
                collect_max_transfers_per_connection=1,
            ),
        )
        await runner.tick_once()
        await runner.wait_idle()

        assert driver.opens == 1
        first, second = await _rows(pool)
        assert (first["status"], first["retry_count"]) == (ItemStatus.QUEUED, 1)
        # 세션을 버렸다는 증거다. 계속 썼다면 둘째 run 이 이 주기에 끝났다.
        assert second["status"] == ItemStatus.QUEUED
        assert second["retry_count"] == 0

        await _make_claimable_now(pool)
        await runner.tick_once()
        await runner.wait_idle()

        assert driver.opens == 2, "새 세션을 열지 않았다"
        assert [row["status"] for row in await _rows(pool)] == [ItemStatus.SUCCEEDED] * 2


# ── 회수와 갱신 ──────────────────────────────────────────────────────
async def test_a_stale_worker_run_is_picked_up_by_another(pool, ftp_server, postgres_dsn, tmp_path):
    """죽은 워커가 물고 있던 run 을 다른 워커가 선점한다."""
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_ftp(pool, ftp_server)
        await _accept(repository, jc, _files(ftp_server, 1))
        held = await repository.claim_one(job_connection_id=jc, worker_id="죽은-워커")
        assert held is not None
        await _backdate_claim(pool, held.run_id, minutes=30)

        (before,) = await _rows(pool)
        assert (before["status"], before["claimed_by"]) == (ItemStatus.RUNNING, "죽은-워커")

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()
        await runner.wait_idle()

        (after,) = await _rows(pool)
        assert after["status"] == ItemStatus.SUCCEEDED
        assert after["claimed_by"] != "죽은-워커", "회수는 됐는데 아무도 다시 선점하지 않았다"


async def test_only_runs_that_are_moving_keep_their_claim(pool, postgres_dsn, tmp_path):
    """바이트가 움직인 run 만 `claimed_at` 이 갱신된다.

    무조건 갱신하면 소켓만 열려 있고 아무것도 안 오는 전송이 영원히 살아
    있는 것으로 보인다. 그것이 정확히 회수하려는 상황이다.
    """
    repository = CollectRunRepository(pool)
    jc = await _register_connection(pool, config={}, secret=None)
    await _accept(repository, jc, ["/a.csv", "/b.csv"])
    moving = await repository.claim_one(job_connection_id=jc, worker_id="w-1")
    stuck = await repository.claim_one(job_connection_id=jc, worker_id="w-2")
    assert moving is not None and stuck is not None

    # 회수 기준(5분)에는 못 미치게 미뤄 둔다. 이 주기에서 회수되면 갱신
    # 여부를 볼 수가 없다.
    moving_at = await _backdate_claim(pool, moving.run_id, minutes=2)
    stuck_at = await _backdate_claim(pool, stuck.run_id, minutes=2)

    runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
    refresh_seconds = runner._settings.collect_claim_refresh_seconds
    now = time.monotonic()
    runner._progress = {
        moving.run_id: now,
        # 갱신 주기보다 오래 조용했다. 진행이 멈춘 run 이다.
        stuck.run_id: now - 2 * refresh_seconds,
    }
    runner._last_refresh = now - refresh_seconds - 1

    await runner.tick_once()

    by_id = {row["run_id"]: row for row in await _rows(pool)}
    assert by_id[moving.run_id]["claimed_at"] > moving_at
    assert by_id[stuck.run_id]["claimed_at"] == stuck_at


# ── 종료 ────────────────────────────────────────────────────────────
async def test_a_stopped_runner_starts_no_new_workers(pool, ftp_server, postgres_dsn, tmp_path):
    """종료 신호를 받은 뒤에는 새 워커를 띄우지 않는다."""
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_ftp(pool, ftp_server)
        await _accept(repository, jc, _files(ftp_server, 4))

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.stop()
        await runner.tick_once()

        assert runner._live(jc) == set()
        assert [row["status"] for row in await _rows(pool)] == [ItemStatus.QUEUED] * 4


async def test_stopping_waits_for_a_transfer_that_is_still_running(
    pool, postgres_dsn, tmp_path, monkeypatch
):
    """진행 중인 전송을 강제로 끊지 않고 끝나기를 기다린다. 끊으면 잘린 파일이 남는다.

    여기서만 아직 끝나지 않았다는 것을 확인하려고 짧은 상한을 쓴다. 부정
    단언을 확인할 다른 방법이 없고, 느린 기계에서는 끝나지 않은 쪽으로 기울어 흔들리지 않는다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectRunRepository(pool)
        jc = await _register_connection(pool, config={}, secret=None)
        driver = _ScriptedDriver([])
        driver.release = asyncio.Event()
        monkeypatch.setattr(collect_service, "get_driver", lambda _type: driver)
        await _accept(repository, jc, ["/a.csv"])

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.start()
        await asyncio.wait_for(driver.started.wait(), timeout=30)

        stopping = asyncio.create_task(runner.stop())
        _, pending = await asyncio.wait({stopping}, timeout=0.3)
        assert stopping in pending, "진행 중인 전송을 두고 먼저 끝났다"

        driver.release.set()
        await asyncio.wait_for(stopping, timeout=30)

        (row,) = await _rows(pool)
        assert row["status"] == ItemStatus.SUCCEEDED


async def test_startup_removes_leftover_temp_files_but_not_live_ones(pool, postgres_dsn, tmp_path):
    """기동할 때 죽은 프로세스가 남긴 임시 파일을 지운다 (설계문서 0002 7장).

    `start()` 의 `_purge_stale_temp_files()` 호출을 지우면 오래된 파일이 남아
    첫 단언이 실패한다. mtime 을 안 보고 전부 지우면 방금 손댄 파일까지
    사라져서 두 번째 단언이 실패한다. 우리 것이 아닌 이름은 건드리지 않는 것도 같이 본다.
    """
    settings = _settings(postgres_dsn, tmp_path, collect_requeue_after_minutes=5)
    work = Path(settings.collect_temp_dir)

    stale = work / "collect-1-deadbeef.tmp"
    stale.write_bytes(b"leftover")
    old = time.time() - 6 * 60
    os.utime(stale, (old, old))

    live = work / "collect-2-cafebabe.tmp"
    live.write_bytes(b"in-flight")

    stranger = work / "something-else.txt"
    stranger.write_bytes(b"not ours")
    os.utime(stranger, (old, old))

    runner = CollectRunner(pool, settings)
    await runner.start()
    await runner.stop()

    assert not stale.exists(), "죽은 프로세스가 남긴 임시 파일이 그대로 남았다"
    assert live.exists(), "방금 손댄 파일을 지웠다. 진행 중인 전송을 중단시키게 된다"
    assert stranger.exists(), "우리 이름이 아닌 파일은 건드리지 않는다"

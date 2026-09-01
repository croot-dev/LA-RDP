"""디스패처와 워커. 상한이 실제로 걸리는지 봅니다.

**백그라운드 루프를 띄우고 sleep 으로 기다리지 않습니다.** `tick_once()` 를
필요한 횟수만큼 부르고 DB 를 조회합니다. 몇 번 만에 끝나는지가 곧 이
컴포넌트의 계약이고, sleep 으로 재는 테스트는 느린 기계에서 흔들립니다.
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

import boto3
import pytest
from moto import mock_aws
from pydantic import BaseModel, ConfigDict

from connector.config import Settings
from connector.domain import NewItem
from connector.drivers.base import Sink
from connector.enums import CollectErrorCode, ItemStatus
from connector.errors import CollectFailure
from connector.repositories.collections import CollectionRepository
from connector.services import collections as collect_service
from connector.services.collections import CollectRunner

#: moto 는 기본적으로 실제 AWS 엔드포인트 패턴만 가로챈다. 임의의 호스트를
#: endpoint_url 로 주면 미리 등록해 두어야 한다. mock_aws 가 초기화되기
#: 그 전에 설정돼 있어야 한다 (tests/integration/test_transfer.py 참고).
_S3_ENDPOINT = "http://127.0.0.1:5000"
os.environ["MOTO_S3_CUSTOM_ENDPOINTS"] = _S3_ENDPOINT

_BUCKET = "ardp"

pytestmark = pytest.mark.asyncio


# ── 도구 ────────────────────────────────────────────────────────────
def _settings(postgres_dsn: str, tmp_path: Path, **overrides: object) -> Settings:
    """이 테스트가 쓰는 설정. 상한은 테스트마다 명시한다.

    `collect_temp_dir` 을 따로 잡는 이유는 이렇다. `ftp_server` 픽스처가 같은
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


async def _register_connection(pool, *, name: str, config: dict, secret: str | None) -> str:
    """`ardp.connections` 에 한 줄 넣고 `job_connection_ref` 를 돌려준다.

    이번 마일스톤에서 `fetch_connection` 은 이 값을 `connection_id` 로 읽는다
    (설계문서 0002 13장).
    """
    async with pool.acquire() as conn:
        connection_id = await conn.fetchval(
            "INSERT INTO ardp.connections (name, connection_type, config, secret) "
            "VALUES ($1, 'ftp', $2::jsonb, $3) RETURNING connection_id",
            name,
            json.dumps(config),
            secret,
        )
    return str(connection_id)


async def _register_ftp(pool, ftp_server, *, name: str = "ftp-1", port: int | None = None) -> str:
    return await _register_connection(
        pool,
        name=name,
        config={
            "host": ftp_server.host,
            "port": port if port is not None else ftp_server.port,
            "base_path": "/",
            "username": ftp_server.user,
        },
        secret=ftp_server.password,
    )


def _files(ftp_server, count: int, *, prefix: str = "f") -> list[NewItem]:
    """원천에 파일을 만들고 그것을 가리키는 항목 목록을 돌려준다."""
    items = []
    for index in range(count):
        name = f"{prefix}-{index}.csv"
        (ftp_server.root / name).write_bytes(f"id,name\n{index},kim\n".encode())
        items.append(NewItem(f"{prefix}-{index}", f"/{name}", f"s3://{_BUCKET}/jobs/{name}"))
    return items


async def _rows(pool) -> list[dict]:
    """항목의 현재 상태. **DB 의 `now()` 를 같이 실어 온다.**

    `next_attempt_at` 은 Postgres 의 시계로 찍힌 값이라 파이썬의
    `datetime.now(UTC)` 와 비교하면 안 된다. 이 개발 환경에서 DB 는 가상
    머신 안에 있고 두 시계가 초 단위로 어긋난다(실측으로 그 차이가 백오프
    5초를 넘겨서 테스트가 실패했다). 미래인지 여부는 같은 시계로만 물을 수 있다.
    """
    async with pool.acquire() as conn:
        found = await conn.fetch(
            "SELECT ticket_id, file_ref, status, retry_count, error_code, claimed_by, "
            "claimed_at, next_attempt_at, now() AS db_now FROM ardp.collection_items "
            "ORDER BY ticket_id"
        )
    return [dict(row) for row in found]


async def _make_claimable_now(pool) -> None:
    """재시도 대기를 시간 대신 값으로 지운다.

    sleep 으로 기다리면 테스트가 느리고 간헐적으로 실패한다.

    **`now()` 로 맞추지 않고 한 시간을 뺀다.** 로컬 Postgres 가 도는 가상 머신의
    시스템 시계는 뒤로 돌아간다. 실측으로 0.35초 되돌아갔고, 그러면 방금 `now()` 로 맞춘
    행이 다음 문장에서 아직 시간이 되지 않은 것으로 판정되어 그 주기를 통째로
    건너뛴다. 이 함수가 뜻하는 것은 지금 집을 수 있다는 것이지 정확히 이 순간이
    아니다.
    """
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE ardp.collection_items SET next_attempt_at = now() - interval '1 hour'"
        )


async def _backdate_claim(pool, ticket_id: int, *, minutes: int) -> datetime:
    """갱신이 멈춘 상태를 만든다. **시각은 DB 가 기록한다.** `_rows` 와 같은 이유다."""
    async with pool.acquire() as conn:
        moved: datetime = await conn.fetchval(
            "UPDATE ardp.collection_items SET claimed_at = now() - make_interval(mins => $2) "
            "WHERE ticket_id = $1 RETURNING claimed_at",
            ticket_id,
            minutes,
        )
    return moved


def _closed_port() -> int:
    """아무도 안 듣는 포트. 붙으면 곧바로 거절당한다."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


async def _repoint_to(pool, job_connection_ref: str, port: int) -> None:
    """죽어 있던 원천이 살아난 상황. 커넥션의 포트만 바꾼다."""
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE ardp.connections SET config = jsonb_set(config, '{port}', to_jsonb($2::int)) "
            "WHERE connection_id = $1",
            int(job_connection_ref),
            port,
        )


class _AnyConfig(BaseModel):
    """가짜 드라이버의 설정. 무엇이 들어와도 통과시킨다."""

    model_config = ConfigDict(extra="allow")


class _ScriptedDriver:
    """접속을 몇 번 열었는지 세는 가짜 드라이버다. 세션 역할도 자기가 한다.

    실제 원천으로는 세션이 죽는 순간을 만들 수 없다. PostgreSQL 은 sink 가
    죽어야 접속을 끊고, 그것을 만들려면 디스크를 채워야 한다. 여기서는 그
    결과(`CollectFailure`)만 그대로 재현한다.
    """

    connection_type = "ftp"
    label = "가짜"
    config_model: type[BaseModel] = _AnyConfig

    def __init__(self, failures: list[CollectFailure | None]) -> None:
        #: copy_to 호출 순서대로 무엇을 낼지 정한다. 목록을 넘어가면 성공한다.
        self._failures = failures
        self.opens = 0
        self.copies = 0
        self.started = asyncio.Event()
        #: 세워 두면 전송이 여기서 멈춘다. 종료 처리를 볼 때 쓴다.
        self.release: asyncio.Event | None = None

    @contextlib.asynccontextmanager
    async def open_session(
        self, config: BaseModel, secret: str | None, *, timeout_seconds: int = 10
    ) -> AsyncIterator["_ScriptedDriver"]:
        self.opens += 1
        yield self

    async def copy_to(self, source_path: str, sink: Sink) -> None:
        index = self.copies
        self.copies += 1
        self.started.set()
        if self.release is not None:
            await self.release.wait()
        failure = self._failures[index] if index < len(self._failures) else None
        if failure is not None:
            raise failure
        sink.write(f"{source_path}\n".encode())


# ── 상한 ────────────────────────────────────────────────────────────
async def test_a_single_source_never_gets_more_workers_than_the_per_connection_limit(
    pool, ftp_server, postgres_dsn, tmp_path
):
    """전역 상한이 8 이어도 원천 하나에는 2 개까지만 붙습니다.

    이것이 없으면 파일 10만 개가 전부 같은 FTP 로 몰립니다.
    고객이 IP 당 접속을 3 개로 제한해 두었으면 그 자체로 실패합니다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_ftp(pool, ftp_server)
        _, accepted, _ = await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=_files(ftp_server, 6),
        )
        # **할 일이 상한보다 넉넉히 있어야 한다.** 2개뿐이면 워커가 2개인
        # 이유가 상한인지 할 일의 개수인지 갈리지 않는다.
        assert accepted == 6
        assert await repository.waiting_by_connection() == {ref: 6}

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()

        # tick_once 는 워커를 띄우고 기다리지 않는다. 돌아온 직후의 개수가
        # 곧 디스패처가 내린 결정이다.
        assert len(runner._live(ref)) == 2

        await runner.wait_idle()

        rows = await _rows(pool)
        assert [row["status"] for row in rows] == [ItemStatus.SUCCEEDED] * 6
        assert len({row["claimed_by"] for row in rows}) <= 2, "상한을 넘는 워커가 붙었다"


async def test_a_second_source_gets_workers_while_the_first_is_busy(
    pool, ftp_server, postgres_dsn, tmp_path
):
    """원천 하나가 상한에 닿아도 다른 원천은 시작합니다.

    상한을 항목을 집은 뒤에 세마포어로 걸면 이것이 깨집니다. 같은 커넥션 항목을
    집은 워커가 슬롯을 점유한 채 대기하기 때문입니다.

    그래서 첫 원천에 **전역 상한(8)보다 많은** 10 개를 넣습니다. 집은 뒤에
    거는 구조라면 첫 원천이 전역 예산을 다 먹고 두 번째 원천은 0 이 됩니다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        busy = await _register_ftp(pool, ftp_server, name="ftp-busy")
        other = await _register_ftp(pool, ftp_server, name="ftp-other")
        _, busy_accepted, _ = await repository.create(
            job_connection_ref=busy,
            source_path="/",
            callback_url=None,
            items=_files(ftp_server, 10, prefix="busy"),
        )
        _, other_accepted, _ = await repository.create(
            job_connection_ref=other,
            source_path="/",
            callback_url=None,
            items=_files(ftp_server, 4, prefix="other"),
        )
        assert (busy_accepted, other_accepted) == (10, 4)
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
    """커넥션이 다섯이어도 동시 전송은 전역 상한을 안 넘습니다.

    커넥션당 상한만 있으면 원천 다섯에 워커 열이 붙습니다. 고객 원천을 지키는
    것은 커넥션당 상한이고, **우리 프로세스를 지키는 것은 이 값**입니다.

    커넥션마다 대기 2개(= 커넥션당 상한과 같음)를 두어, 워커가 셋인 이유가
    할 일이 모자라서 그런 것이 아니게 만듭니다. 상한이 없으면 10개가 뜹니다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        refs = []
        for index in range(5):
            ref = await _register_ftp(pool, ftp_server, name=f"ftp-{index}")
            _, accepted, _ = await repository.create(
                job_connection_ref=ref,
                source_path="/",
                callback_url=None,
                items=_files(ftp_server, 2, prefix=f"s{index}"),
            )
            assert accepted == 2
            refs.append(ref)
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

        live = {ref: len(runner._live(ref)) for ref in refs}
        assert sum(live.values()) == 3, f"전역 상한을 넘겼다: {live}"
        assert max(live.values()) <= 2, f"커넥션당 상한을 넘겼다: {live}"

        # 상한이 남은 커넥션을 굶기지 않는다. 주기를 더 돌면 전부 끝난다.
        for _ in range(6):
            await runner.tick_once()
            await runner.wait_idle()
        assert [row["status"] for row in await _rows(pool)] == [ItemStatus.SUCCEEDED] * 10


# ── 전송 ────────────────────────────────────────────────────────────
async def test_every_queued_item_ends_up_transferred(pool, ftp_server, postgres_dsn, tmp_path):
    """파일 20 개를 넣으면 20 개가 succeeded 가 됩니다."""
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_ftp(pool, ftp_server)
        collection_id, accepted, _ = await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=_files(ftp_server, 20),
        )
        assert accepted == 20, "20 개가 실제로 들어갔는지부터 본다"

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()
        await runner.wait_idle()

        rows = await _rows(pool)
        assert [row["status"] for row in rows] == [ItemStatus.SUCCEEDED] * 20
        collection = await repository.get(collection_id)
        assert collection is not None
        assert (collection.item_count, collection.succeeded_count) == (20, 20)
        # 상태만 보면 옮겼다고 기록한 것까지밖에 알 수 없다. 실제로 올라갔는지 확인한다.
        assert len(_keys()) == 20


# ── 실패 ────────────────────────────────────────────────────────────
async def test_a_temporary_failure_is_retried_and_then_reported_as_failed(
    pool, postgres_dsn, tmp_path, monkeypatch
):
    """일시적 오류를 두 번 더 시도하고, 그래도 안 되면 실패로 보고합니다.

    **접속은 되고 항목 하나가 실패하는 상황입니다.** 접속 자체가 안 되는 것은
    다른 사건이고 그쪽은 재시도 예산을 쓰지 않습니다.
    `test_a_source_that_is_down_does_not_burn_the_retry_budget` 이 봅니다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_connection(pool, name="scripted", config={}, secret=None)
        stalled = CollectFailure(CollectErrorCode.TIMEOUT, "원천이 응답을 멈췄다")
        driver = _ScriptedDriver([stalled] * 5)
        monkeypatch.setattr(collect_service, "get_driver", lambda _type: driver)

        collection_id, accepted, _ = await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=[NewItem("f-1", "/a.csv", f"s3://{_BUCKET}/jobs/a.csv")],
        )
        assert accepted == 1

        runner = CollectRunner(
            pool,
            _settings(
                postgres_dsn,
                tmp_path,
                collect_max_concurrent_transfers=1,
                collect_max_transfers_per_connection=1,
            ),
        )

        # 최초 시도와 재시도 둘, 모두 세 주기다 (collect_max_retries = 2).
        for expected_retry_count in (1, 2):
            await runner.tick_once()
            await runner.wait_idle()
            (row,) = await _rows(pool)
            assert row["status"] == ItemStatus.QUEUED
            assert row["retry_count"] == expected_retry_count
            # 곧바로 다시 집히면 백오프가 없는 것이다.
            assert row["next_attempt_at"] > row["db_now"]
            await _make_claimable_now(pool)

        await runner.tick_once()
        await runner.wait_idle()

        (row,) = await _rows(pool)
        assert row["status"] == ItemStatus.FAILED
        assert row["error_code"] == CollectErrorCode.TIMEOUT
        assert row["retry_count"] == 2
        assert driver.copies == 3, "최초 포함 세 번을 시도했어야 한다"
        collection = await repository.get(collection_id)
        assert collection is not None and collection.failed_count == 1


async def test_a_source_that_is_down_does_not_burn_the_retry_budget(
    pool, ftp_server, postgres_dsn, tmp_path
):
    """원천이 안 뜨는 동안에는 재시도 예산을 쓰지 않습니다.

    접속이 안 섰다는 것은 이 항목들이 **시도된 적이 없다**는 뜻입니다. 시도 없이
    예산을 깎으면 20초(5초 + 15초 백오프)짜리 순단 하나로 그 커넥션의 대기 항목
    전체가 실패가 됩니다. 10만 건짜리 요청 하나가 그렇게 실패합니다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_ftp(pool, ftp_server, port=_closed_port())
        _, accepted, _ = await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=_files(ftp_server, 3),
        )
        assert accepted == 3

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))

        # 예산을 쓴다면 collect_max_retries = 2 라 세 주기 만에 전부 failed 다.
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
        await _repoint_to(pool, ref, ftp_server.port)
        await runner.tick_once()
        await runner.wait_idle()

        rows = await _rows(pool)
        assert [row["status"] for row in rows] == [ItemStatus.SUCCEEDED] * 3


async def test_a_permanent_failure_is_not_retried(pool, ftp_server, postgres_dsn, tmp_path):
    """없는 파일을 세 번 찾지 않습니다."""
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_ftp(pool, ftp_server)
        # 파일을 만들지 않는다. RETR 이 550 으로 거절당한다.
        _, accepted, _ = await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=[NewItem("f-1", "/missing.csv", f"s3://{_BUCKET}/jobs/missing.csv")],
        )
        assert accepted == 1

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()
        await runner.wait_idle()

        (row,) = await _rows(pool)
        assert row["status"] == ItemStatus.FAILED
        assert row["error_code"] == CollectErrorCode.SOURCE_NOT_FOUND
        assert row["retry_count"] == 0, "다시 해도 같은 결과인 것을 다시 했다"

        # 다음 주기에 아무도 이것을 다시 집지 않는다.
        await runner.tick_once()
        assert runner._live(ref) == set()
        await runner.wait_idle()
        assert (await _rows(pool))[0]["retry_count"] == 0


async def test_a_worker_survives_an_unclassified_failure(pool, ftp_server, postgres_dsn, tmp_path):
    """분류할 수 없는 실패 하나로 워커가 죽지 않습니다.

    `collect_temp_dir` 이 없으면 `transfer_one` 의 `tmp.open("wb")` 가
    `ENOENT` 를 낸다. `_of_temp_file_exception` 이 그것을 `UNKNOWN` 으로
    분류하므로 재시도 대상이 아니고, 워커는 그 항목을 실패로 적은 뒤 다음
    항목을 계속 집어야 한다. 워커가 하나뿐인 상황에서 두 항목이 둘 다
    정리되는지 본다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_ftp(pool, ftp_server)
        _, accepted, _ = await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=_files(ftp_server, 2),
        )
        assert accepted == 2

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
        assert len(runner._live(ref)) == 1, "워커가 하나여야 죽지 않았다는 것을 확인할 수 있다"
        await runner.wait_idle()

        rows = await _rows(pool)
        assert [row["status"] for row in rows] == [ItemStatus.FAILED] * 2
        assert {row["error_code"] for row in rows} == {CollectErrorCode.UNKNOWN}


async def test_a_missing_connection_fails_the_waiting_items(pool, postgres_dsn, tmp_path):
    """커넥션을 못 찾으면 대기 항목이 영원히 대기하지 않고 실패로 보고됩니다."""
    repository = CollectionRepository(pool)
    _, accepted, _ = await repository.create(
        job_connection_ref="99999",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-1", "/a.csv", f"s3://{_BUCKET}/jobs/a.csv")],
    )
    assert accepted == 1

    runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
    await runner.tick_once()
    await runner.wait_idle()

    (row,) = await _rows(pool)
    assert row["status"] == ItemStatus.FAILED
    assert row["error_code"] == CollectErrorCode.CONNECTION_NOT_FOUND


# ── 세션 ────────────────────────────────────────────────────────────
async def test_a_worker_drops_a_session_that_may_have_died(
    pool, postgres_dsn, tmp_path, monkeypatch
):
    """접속에 관한 실패 뒤에는 그 세션을 버리고, 다음 주기가 새 세션으로 잇습니다.

    PostgreSQL 은 sink 가 죽으면 접속을 끊고 그 뒤의 `copy_to` 를 UNREACHABLE
    로 거절합니다. FTP 는 실패 뒤에도 같은 접속을 계속 씁니다. **어느 쪽인지
    워커는 모릅니다.** 그래서 묻지 않고 버립니다. 안 버리면 원천 하나가
    디스크 부족 한 번으로 통째로 멈춥니다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_connection(pool, name="scripted", config={}, secret=None)
        driver = _ScriptedDriver([CollectFailure(CollectErrorCode.UNREACHABLE, "접속이 끊겼다")])
        monkeypatch.setattr(collect_service, "get_driver", lambda _type: driver)

        _, accepted, _ = await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=[
                NewItem("f-1", "/a.csv", f"s3://{_BUCKET}/jobs/a.csv"),
                NewItem("f-2", "/b.csv", f"s3://{_BUCKET}/jobs/b.csv"),
            ],
        )
        assert accepted == 2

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
        # **세션을 버렸다는 증거다.** 계속 썼다면 둘째 항목이 이 주기에 끝났다.
        assert second["status"] == ItemStatus.QUEUED
        assert second["retry_count"] == 0

        await _make_claimable_now(pool)
        await runner.tick_once()
        await runner.wait_idle()

        assert driver.opens == 2, "새 세션을 열지 않았다"
        assert [row["status"] for row in await _rows(pool)] == [ItemStatus.SUCCEEDED] * 2


# ── 회수와 갱신 ──────────────────────────────────────────────────────
async def test_a_stale_worker_item_is_picked_up_by_another(
    pool, ftp_server, postgres_dsn, tmp_path
):
    """죽은 워커가 물고 있던 항목을 다른 워커가 집습니다."""
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_ftp(pool, ftp_server)
        await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=_files(ftp_server, 1),
        )
        held = await repository.claim_one(job_connection_ref=ref, worker_id="죽은-워커")
        assert held is not None
        await _backdate_claim(pool, held.ticket_id, minutes=30)

        (before,) = await _rows(pool)
        assert (before["status"], before["claimed_by"]) == (ItemStatus.RUNNING, "죽은-워커")

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.tick_once()
        await runner.wait_idle()

        (after,) = await _rows(pool)
        assert after["status"] == ItemStatus.SUCCEEDED
        assert after["claimed_by"] != "죽은-워커", "회수는 됐는데 아무도 다시 안 집었다"


async def test_only_items_that_are_moving_keep_their_claim(pool, postgres_dsn, tmp_path):
    """바이트가 움직인 항목만 `claimed_at` 이 갱신됩니다.

    무조건 갱신하면 소켓만 열려 있고 아무것도 안 오는 전송이 영원히 살아
    있는 것으로 보입니다. 그것이 정확히 회수하려는 상황입니다.
    """
    repository = CollectionRepository(pool)
    ref = await _register_connection(pool, name="ftp-1", config={}, secret=None)
    await repository.create(
        job_connection_ref=ref,
        source_path="/",
        callback_url=None,
        items=[
            NewItem("f-1", "/a.csv", f"s3://{_BUCKET}/jobs/a.csv"),
            NewItem("f-2", "/b.csv", f"s3://{_BUCKET}/jobs/b.csv"),
        ],
    )
    moving = await repository.claim_one(job_connection_ref=ref, worker_id="w-1")
    stuck = await repository.claim_one(job_connection_ref=ref, worker_id="w-2")
    assert moving is not None and stuck is not None

    # 회수 기준(5분)에는 못 미치게 미뤄 둔다. 이 주기에서 회수되면 갱신
    # 여부를 볼 수가 없다.
    moving_at = await _backdate_claim(pool, moving.ticket_id, minutes=2)
    stuck_at = await _backdate_claim(pool, stuck.ticket_id, minutes=2)

    runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
    refresh_seconds = runner._settings.collect_claim_refresh_seconds
    now = time.monotonic()
    runner._progress = {
        moving.ticket_id: now,
        # 갱신 주기보다 오래 조용했다. 진행이 멈춘 항목이다.
        stuck.ticket_id: now - 2 * refresh_seconds,
    }
    runner._last_refresh = now - refresh_seconds - 1

    await runner.tick_once()

    by_id = {row["ticket_id"]: row for row in await _rows(pool)}
    assert by_id[moving.ticket_id]["claimed_at"] > moving_at
    assert by_id[stuck.ticket_id]["claimed_at"] == stuck_at


# ── 종료 ────────────────────────────────────────────────────────────
async def test_a_stopped_runner_starts_no_new_workers(pool, ftp_server, postgres_dsn, tmp_path):
    """종료 신호를 받은 뒤에는 새 워커를 띄우지 않습니다."""
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_ftp(pool, ftp_server)
        _, accepted, _ = await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=_files(ftp_server, 4),
        )
        assert accepted == 4

        runner = CollectRunner(pool, _settings(postgres_dsn, tmp_path))
        await runner.stop()
        await runner.tick_once()

        assert runner._live(ref) == set()
        assert [row["status"] for row in await _rows(pool)] == [ItemStatus.QUEUED] * 4


async def test_stopping_waits_for_a_transfer_that_is_still_running(
    pool, postgres_dsn, tmp_path, monkeypatch
):
    """진행 중인 전송을 강제로 끊지 않고 끝나기를 기다립니다.

    끊으면 오브젝트 스토리지에 잘린 파일이 남습니다.

    **여기서만** 아직 끝나지 않았다는 것을 확인하려고 짧은 상한을 씁니다. 부정
    단언을 확인할 다른 방법이 없고, 느린 기계에서는 더 확실히 끝나지 않은 쪽으로
    기울어 흔들리지 않습니다.
    """
    with mock_aws():
        _make_bucket()
        repository = CollectionRepository(pool)
        ref = await _register_connection(pool, name="scripted", config={}, secret=None)
        driver = _ScriptedDriver([])
        driver.release = asyncio.Event()
        monkeypatch.setattr(collect_service, "get_driver", lambda _type: driver)

        await repository.create(
            job_connection_ref=ref,
            source_path="/",
            callback_url=None,
            items=[NewItem("f-1", "/a.csv", f"s3://{_BUCKET}/jobs/a.csv")],
        )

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
    """기동할 때 죽은 프로세스가 남긴 임시 파일을 지웁니다 (설계문서 0002 7장).

    ── 왜 필요한가 ───────────────────────────────────────────────
    `transfer_one` 의 `finally` 는 프로세스가 살아 있을 때만 돈다. SIGKILL·OOM·
    컨테이너 강제 종료에는 실행되지 않아서, 그때마다 최대 동시 전송 수와 파일 크기의 곱만큼
    만큼 남는다. 아무도 안 지우면 README 의 디스크 계산식이 거짓이 되고 결국
    디스크가 찬다.

    ── 무엇이 이 테스트를 빨갛게 만드는가 ────────────────────────
    `start()` 의 `_purge_stale_temp_files()` 호출을 지우면 오래된 파일이 남아
    첫 단언이 실패한다. 반대로 mtime 을 안 보고 전부 지우면 방금 손댄 파일까지
    사라져서 두 번째 단언이 실패한다. 그것이 진행 중인 전송의 파일을 지웠다는
    모양이다. 우리 것이 아닌 이름은 건드리지 않는 것도 같이 본다.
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

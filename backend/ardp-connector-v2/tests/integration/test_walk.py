"""walk 는 목록만 만들고 파일 내용은 읽지 않는다 (spec 9장 d)."""

from __future__ import annotations

import ftplib
from urllib.parse import urlparse

import asyncpg
import pytest

from connector.drivers.ftp import FtpConfig, FtpDriver
from connector.drivers.postgres import PostgresConfig, PostgresDriver
from connector.errors import ScanSourceLost, ScanTargetUnreadable
from tests.integration.conftest import FtpFixture


async def collect(iterator):
    return [item async for item in iterator]


@pytest.fixture()
def tree(ftp_server: FtpFixture) -> FtpFixture:
    root = ftp_server.root
    (root / "customer_2026_07.csv").write_bytes(b"a" * 100)
    (root / "archive_2025.zip").write_bytes(b"b" * 50)
    nested = root / "daily"
    nested.mkdir()
    (nested / "상담이력.json").write_bytes(b"c" * 10)
    # 두 단계 아래가 있어야 max_depth 의 부등호를 시험할 수 있다.
    # 한 칸까지만 있으면 `<` 와 `<=` 가 같은 답을 낸다 (fix round 1 참고).
    deeper = nested / "2026"
    deeper.mkdir()
    (deeper / "월간요약.tsv").write_bytes(b"d" * 20)
    return ftp_server


@pytest.fixture()
def ftp_config(tree: FtpFixture) -> tuple[FtpConfig, str]:
    return (
        FtpConfig(host=tree.host, port=tree.port, base_path="/", username=tree.user),
        tree.password,
    )


async def test_walk_finds_files_in_subdirectories(ftp_config):
    config, password = ftp_config

    items = await collect(FtpDriver().walk(config, password, path="/", max_depth=20))

    assert {item.name for item in items} == {
        "customer_2026_07.csv",
        "archive_2025.zip",
        "상담이력.json",
        "월간요약.tsv",
    }


async def test_source_path_is_absolute_and_unique(ftp_config):
    """source_path 가 스캔 안에서 유일해야 재스캔 때 선택을 살릴 수 있다."""
    config, password = ftp_config

    items = await collect(FtpDriver().walk(config, password, path="/", max_depth=20))
    paths = [item.source_path for item in items]

    assert len(paths) == len(set(paths))
    assert "/daily/상담이력.json" in paths


async def test_item_type_is_the_lowercase_extension(ftp_config):
    """소문자로 저장한다. 필터가 'CSV' 인지 'csv' 인지 매번 확인하지 않기 위해서다."""
    config, password = ftp_config

    items = {
        i.name: i for i in await collect(FtpDriver().walk(config, password, path="/", max_depth=20))
    }

    assert items["customer_2026_07.csv"].item_type == "csv"
    assert items["상담이력.json"].item_type == "json"


async def test_archives_are_marked_not_dropped(ftp_config):
    """**스캔은 압축 파일도 다 담고 표시만 해 둔다** (spec 7장).

    스캔 옵션으로 만들면 토글 한 번에 237개를 다시 훑어야 한다.
    """
    config, password = ftp_config

    items = {
        i.name: i for i in await collect(FtpDriver().walk(config, password, path="/", max_depth=20))
    }

    assert items["archive_2025.zip"].is_archive is True
    assert items["customer_2026_07.csv"].is_archive is False


async def test_sizes_are_real_not_guessed(ftp_config):
    config, password = ftp_config

    items = {
        i.name: i for i in await collect(FtpDriver().walk(config, password, path="/", max_depth=20))
    }

    assert items["customer_2026_07.csv"].size_bytes == 100


async def test_max_depth_stops_the_recursion(tree: FtpFixture):
    """고객이 최상위 경로를 넣으면 스캔이 끝나지 않는다. 상한이 그것을 막는다."""
    config = FtpConfig(host=tree.host, port=tree.port, base_path="/", username=tree.user)

    items = await collect(FtpDriver().walk(config, tree.password, path="/", max_depth=1))

    assert "상담이력.json" not in {item.name for item in items}


async def test_max_depth_counts_levels_of_directories_listed(tree: FtpFixture):
    """`max_depth` 는 나열할 디렉터리 계층의 수다. 1 이면 최상위만, 2 면 한 단계 더 내려간다.

    **두 단언이 한 쌍이다.** 앞의 것은 2 면 한 단계는 내려간다는 것을, 뒤의 것은
    2 면 거기까지라는 것을 확인한다. 뒤의 것이 있어야 부등호가 지켜진다.
    `depth + 1 == max_depth` 가 `<` 와 `<=` 를 가르는 유일한 자리이고,
    그 자리는 두 칸 아래가 있어야 만들어진다.
    """
    config = FtpConfig(host=tree.host, port=tree.port, base_path="/", username=tree.user)

    names = {
        item.name
        for item in await collect(FtpDriver().walk(config, tree.password, path="/", max_depth=2))
    }

    assert "상담이력.json" in names, "max_depth=2 면 한 칸은 내려가야 한다"
    assert "월간요약.tsv" not in names, "max_depth=2 인데 두 칸 아래까지 내려갔다"


async def test_an_unreadable_target_fails_instead_of_looking_empty(tree: FtpFixture):
    """**지목한 곳을 못 읽으면 실패다.**

    빈 목록을 0개였다는 뜻으로 반환하면 경로 오타나 권한 누락이 화면에는
    그 폴더가 비었다는 안내로 보인다. 고객은 그것을 신고하지 않는다.
    """
    config = FtpConfig(host=tree.host, port=tree.port, base_path="/", username=tree.user)

    with pytest.raises(ScanTargetUnreadable):
        await collect(FtpDriver().walk(config, tree.password, path="/없는경로", max_depth=20))


async def test_one_unreadable_folder_is_skipped_not_fatal(tree: FtpFixture, monkeypatch):
    """하위 폴더 하나의 권한 누락으로 20만 개짜리 스캔을 죽이지 않는다."""
    config = FtpConfig(host=tree.host, port=tree.port, base_path="/", username=tree.user)
    real_mlsd = ftplib.FTP.mlsd

    def mlsd(self, path="", facts=[]):  # noqa: B006 (ftplib 의 원래 서명이다)
        if path.rstrip("/").endswith("daily"):
            raise ftplib.error_perm("550 Permission denied")  # noqa: S321 (가짜 실패이며 실제 통신이 아니다)
        return real_mlsd(self, path, facts)

    monkeypatch.setattr(ftplib.FTP, "mlsd", mlsd)

    items = await collect(FtpDriver().walk(config, tree.password, path="/", max_depth=20))

    # 최상위는 읽혔고, 그 아래 한 단계만 빠진다.
    assert items
    assert "상담이력.json" not in {item.name for item in items}


async def test_a_dead_connection_mid_walk_is_not_an_empty_folder(tree: FtpFixture, monkeypatch):
    """**연결이 끊기면 잘린 목록을 완전한 목록이라고 하지 않는다.**

    같은 `mlsd` 실패인데 NOOP 이 응답하지 않는다. 그것이 두 사건을 구분한다.
    """
    config = FtpConfig(host=tree.host, port=tree.port, base_path="/", username=tree.user)
    real_mlsd = ftplib.FTP.mlsd

    def mlsd(self, path="", facts=[]):  # noqa: B006 (ftplib 의 원래 서명이다)
        if path.rstrip("/").endswith("daily"):
            raise ftplib.error_temp("421 Service not available")  # noqa: S321 (가짜 실패이며 실제 통신이 아니다)
        return real_mlsd(self, path, facts)

    def dead_noop(self, cmd):
        raise ftplib.error_temp("421 Service not available")  # noqa: S321 (가짜 실패이며 실제 통신이 아니다)

    monkeypatch.setattr(ftplib.FTP, "mlsd", mlsd)
    monkeypatch.setattr(ftplib.FTP, "voidcmd", dead_noop)

    with pytest.raises(ScanSourceLost):
        await collect(FtpDriver().walk(config, tree.password, path="/", max_depth=20))


async def test_postgres_walk_lists_tables_not_files(postgres_dsn: str):
    parsed = urlparse(postgres_dsn)
    config = PostgresConfig(
        host=parsed.hostname or "",
        port=parsed.port or 5432,
        database=(parsed.path or "").lstrip("/"),
        username=parsed.username or "",
        is_ssl=False,
    )

    items = await collect(PostgresDriver().walk(config, parsed.password, path="ardp", max_depth=1))
    by_path = {item.source_path: item for item in items}

    assert "ardp.connections" in by_path
    assert by_path["ardp.connections"].name == "connections"
    assert by_path["ardp.connections"].item_type == "table"


async def test_postgres_walk_finds_materialized_views_and_marks_kinds(postgres_dsn: str):
    """**`information_schema.tables` 에는 materialized view 가 없다.**

    matview 를 쓰는 스키마를 스캔하면 목록이 조용히 짧아지고 스캔은 `done` 으로
    끝난다. `pg_class.relkind` 로 바꿔 table·view·materialized_view 를 구분해
    낸다. 뷰는 저장 공간이 없어 `size_bytes` 가 `None` 이어야 한다.

    **전용 스키마를 쓰고 끝나면 지운다.** 다른 테스트가 같은 DB 를 쓰기 때문이다.
    """
    parsed = urlparse(postgres_dsn)
    conn = await asyncpg.connect(postgres_dsn)
    try:
        await conn.execute("DROP SCHEMA IF EXISTS walk_relkind_test CASCADE")
        await conn.execute("CREATE SCHEMA walk_relkind_test")
        await conn.execute("CREATE TABLE walk_relkind_test.t1 (id int)")
        await conn.execute("CREATE VIEW walk_relkind_test.v1 AS SELECT * FROM walk_relkind_test.t1")
        await conn.execute(
            "CREATE MATERIALIZED VIEW walk_relkind_test.m1 AS SELECT * FROM walk_relkind_test.t1"
        )

        config = PostgresConfig(
            host=parsed.hostname or "",
            port=parsed.port or 5432,
            database=(parsed.path or "").lstrip("/"),
            username=parsed.username or "",
            is_ssl=False,
        )
        items = await collect(
            PostgresDriver().walk(config, parsed.password, path="walk_relkind_test", max_depth=1)
        )
    finally:
        await conn.execute("DROP SCHEMA IF EXISTS walk_relkind_test CASCADE")
        await conn.close()

    by_name = {item.name: item for item in items}
    assert by_name.keys() == {"t1", "v1", "m1"}
    assert by_name["t1"].item_type == "table"
    assert by_name["v1"].item_type == "view"
    assert by_name["m1"].item_type == "materialized_view"
    assert by_name["t1"].size_bytes is not None
    assert by_name["v1"].size_bytes is None


async def test_postgres_leaves_modified_at_empty(postgres_dsn: str):
    """**모르는 것을 오늘로 채우지 않는다.** DB 에는 테이블의 마지막 변경 시각이 없다."""
    parsed = urlparse(postgres_dsn)
    config = PostgresConfig(
        host=parsed.hostname or "",
        port=parsed.port or 5432,
        database=(parsed.path or "").lstrip("/"),
        username=parsed.username or "",
        is_ssl=False,
    )

    items = await collect(PostgresDriver().walk(config, parsed.password, path="ardp", max_depth=1))

    assert items
    assert all(item.modified_at is None for item in items)

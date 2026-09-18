"""FtpDriver.verify_direction 이 읽기와 쓰기를 실제로 시도해서 확인하는지 본다.

FTP 에는 Postgres 의 `has_schema_privilege` 같은 권한 조회가 없다. 해 보는 것이
유일하게 확실한 방법이고, 그래서 쓰기 검증은 임시 파일을 만들었다 지운다.
"""

from __future__ import annotations

from src.drivers.ftp import FtpConfig, FtpDriver
from src.enums import ProbeCode

from .conftest import FtpFixture


def _config_of(server: FtpFixture, *, base_path: str = "/") -> FtpConfig:
    return FtpConfig(host=server.host, port=server.port, base_path=base_path, username=server.user)


async def test_a_readable_directory_passes_the_source_check(ftp_server: FtpFixture):
    (ftp_server.root / "a.csv").write_bytes(b"x")

    result = await FtpDriver().verify_direction(
        _config_of(ftp_server), ftp_server.password, direction_type="source"
    )

    assert result.connected is True
    assert result.code is ProbeCode.OK


async def test_a_writable_directory_passes_the_destination_check(ftp_server: FtpFixture):
    result = await FtpDriver().verify_direction(
        _config_of(ftp_server), ftp_server.password, direction_type="destination"
    )

    assert result.connected is True


async def test_the_write_probe_leaves_nothing_behind(ftp_server: FtpFixture):
    """**검증이 흔적을 남기면 안 된다.** 목적지 디렉터리에 정체 모를 파일이 쌓인다."""
    await FtpDriver().verify_direction(
        _config_of(ftp_server), ftp_server.password, direction_type="destination"
    )

    assert list(ftp_server.root.iterdir()) == []


async def test_a_readonly_directory_fails_the_destination_check(readonly_ftp_server: FtpFixture):
    """읽기는 되고 쓰기만 안 되는 경우다. 접속 검사만으로는 통과한다."""
    result = await FtpDriver().verify_direction(
        _config_of(readonly_ftp_server), readonly_ftp_server.password, direction_type="destination"
    )

    assert result.connected is False


async def test_a_readonly_directory_still_passes_the_source_check(readonly_ftp_server: FtpFixture):
    """같은 서버가 source 로는 통과해야 한다. 아니면 위 테스트는 접속이 안 된 것을 본 것이다."""
    result = await FtpDriver().verify_direction(
        _config_of(readonly_ftp_server), readonly_ftp_server.password, direction_type="source"
    )

    assert result.connected is True


async def test_a_missing_directory_fails(ftp_server: FtpFixture):
    result = await FtpDriver().verify_direction(
        _config_of(ftp_server, base_path="/no-such-directory"),
        ftp_server.password,
        direction_type="source",
    )

    assert result.connected is False


async def test_the_write_probe_name_does_not_start_with_a_dot(
    store_only_ftp_server: FtpFixture,
):
    """**점으로 시작하는 이름을 쓰면 안 된다.** pure-ftpd 는 그것을 553 으로 거절한다.

    2026-09-18 에 실제 인프라에서 걸렸다. pyftpdlib 은 막지 않아서 이 파일의 다른
    테스트가 전부 통과하는 동안 목적지 등록이 운영에서는 하나도 되지 않는 상태였다.

    지우기 권한이 없는 서버를 쓰는 이유는 그 파일이 남아야 이름을 볼 수 있어서다.
    """
    result = await FtpDriver().verify_direction(
        _config_of(store_only_ftp_server),
        store_only_ftp_server.password,
        direction_type="destination",
    )

    assert result.connected is True
    left = [path.name for path in store_only_ftp_server.root.iterdir()]
    assert len(left) == 1, f"검증이 만든 파일이 하나여야 한다: {left}"
    assert not left[0].startswith("."), f"점으로 시작하는 이름이다: {left[0]}"

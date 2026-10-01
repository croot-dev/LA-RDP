"""FTP 세션. 실제로 파일을 옮겨 오는지 봅니다."""

import contextlib
import io

import pytest

from src.drivers.ftp import _CHUNK, FtpConfig, FtpDriver
from src.enums import CollectErrorCode
from src.errors import CollectFailure

pytestmark = pytest.mark.asyncio


@contextlib.contextmanager
def _collecting(made: list[tuple[str, str, bytes]]):
    """검사용 팩토리. 드라이버가 연 이름과 role 과 쓴 바이트를 모은다."""

    def open_sink(name: str, *, role: str = "artifact"):
        @contextlib.asynccontextmanager
        async def one():
            buffer = io.BytesIO()
            yield buffer
            made.append((name, role, buffer.getvalue()))

        return one()

    yield open_sink


class _FailAfterFirstWrite:
    """두 번째 `write` 부터 디스크 부족을 흉내 낸다.

    첫 번째 호출은 성공시켜야 전송이 시작된 뒤에 실패하는 경로가 된다.
    첫 호출부터 실패하면 데이터 커넥션이 아예 안 열렸을 수도 있는 550 과
    다를 게 없다.
    """

    def __init__(self) -> None:
        self.calls = 0

    def write(self, data: bytes) -> int:
        self.calls += 1
        if self.calls >= 2:
            raise OSError(28, "No space left on device")
        return len(data)


async def test_copying_a_file_through_a_session(ftp_server):
    (ftp_server.root / "a.csv").write_bytes(b"id,name\n1,kim\n")
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )
    made: list[tuple[str, str, bytes]] = []

    with _collecting(made) as open_sink:
        async with driver.open_session(config, ftp_server.password) as session:
            await session.copy_all("/a.csv", open_sink)

    assert made == [("a.csv", "primary", b"id,name\n1,kim\n")]


async def test_a_binary_file_arrives_byte_for_byte(ascii_converting_ftp_server):
    """ASCII 모드에서 줄바꿈을 변환하는 서버에서도 바이너리가 그대로 옮겨진다."""
    ftp_server = ascii_converting_ftp_server
    original = b"%PDF-1.7\n\x00\xff\n%%EOF\n"
    (ftp_server.root / "a.pdf").write_bytes(original)
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )
    made: list[tuple[str, str, bytes]] = []

    with _collecting(made) as open_sink:
        async with driver.open_session(config, ftp_server.password) as session:
            await session.copy_all("/a.pdf", open_sink)

    assert made == [("a.pdf", "primary", original)]


async def test_one_session_copies_several_files(ftp_server):
    """접속을 유지한 채 여러 개를 옮깁니다. 이것이 세션을 둔 이유입니다."""
    for i in range(3):
        (ftp_server.root / f"{i}.csv").write_bytes(f"{i}".encode())
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )
    made: list[tuple[str, str, bytes]] = []

    with _collecting(made) as open_sink:
        async with driver.open_session(config, ftp_server.password) as session:
            for i in range(3):
                await session.copy_all(f"/{i}.csv", open_sink)

    assert [bytes_ for _, _, bytes_ in made] == [b"0", b"1", b"2"]


async def test_a_missing_file_fails_with_a_code(ftp_server):
    """화면이 문자열을 파싱하지 않아도 되게 합니다."""
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )

    made: list[tuple[str, str, bytes]] = []

    with _collecting(made) as open_sink:
        async with driver.open_session(config, ftp_server.password) as session:
            with pytest.raises(CollectFailure) as caught:
                await session.copy_all("/nope.csv", open_sink)

    assert caught.value.code is CollectErrorCode.SOURCE_NOT_FOUND


async def test_the_session_still_works_after_a_missing_file(ftp_server):
    """실패한 뒤에도 같은 접속으로 다음 항목을 옮깁니다.

    **이 실패는 데이터 커넥션을 열지 않습니다.** `RETR` 이 550 으로 즉시
    거절되므로 남을 응답도, 어긋날 제어 채널도 원래 없습니다. 전송이
    전송이 시작된 뒤에 실패하는 경로는
    `test_the_session_still_works_after_a_write_failure_mid_transfer` 가
    따로 봅니다.
    """
    (ftp_server.root / "b.csv").write_bytes(b"ok")
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )
    made: list[tuple[str, str, bytes]] = []

    with _collecting(made) as open_sink:
        async with driver.open_session(config, ftp_server.password) as session:
            with pytest.raises(CollectFailure):
                await session.copy_all("/nope.csv", open_sink)
            await session.copy_all("/b.csv", open_sink)

    assert made[-1] == ("b.csv", "primary", b"ok")


async def test_a_write_failure_after_transfer_started_fails_with_a_code(ftp_server):
    """`sink.write` 가 디스크 부족으로 실패해도 `CollectFailure` 로 감쌉니다.

    파일을 `_CHUNK` 보다 크게 둬서 `recv`·`write` 가 최소 두 번은 돌게
    합니다. 그래야 전송이 시작된 뒤에 실패하는 경로를 실제로 거칩니다.
    """
    (ftp_server.root / "big.csv").write_bytes(b"x" * (3 * _CHUNK))
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )

    @contextlib.asynccontextmanager
    async def failing_sink(name: str, *, role: str = "artifact"):
        yield _FailAfterFirstWrite()

    async with driver.open_session(config, ftp_server.password) as session:
        with pytest.raises(CollectFailure) as caught:
            await session.copy_all("/big.csv", failing_sink)

    assert caught.value.code is CollectErrorCode.DISK_FULL


async def test_the_session_still_works_after_a_write_failure_mid_transfer(ftp_server):
    """전송이 시작된 뒤에 실패해도 같은 접속으로 다음 항목을 옮깁니다.

    `copy_all` 이 실패한 전송 뒤 `voidresp` 를 안 부르면, 서버가 보낸
    226/426 응답이 제어 채널에 남아 다음 `RETR` 의 응답으로 잘못 읽힙니다.
    550(파일 없음)은 데이터 커넥션을 아예 안 열어서 이 경로를 못 잡습니다
    여기서는 바이트가 실제로 오간 뒤에 sink 쪽에서 실패하도록 만듭니다.
    """
    (ftp_server.root / "big.csv").write_bytes(b"x" * (3 * _CHUNK))
    (ftp_server.root / "c.csv").write_bytes(b"ok")
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )
    made: list[tuple[str, str, bytes]] = []

    @contextlib.asynccontextmanager
    async def failing_sink(name: str, *, role: str = "artifact"):
        yield _FailAfterFirstWrite()

    with _collecting(made) as open_sink:
        async with driver.open_session(config, ftp_server.password) as session:
            with pytest.raises(CollectFailure):
                await session.copy_all("/big.csv", failing_sink)
            await session.copy_all("/c.csv", open_sink)

    assert made == [("c.csv", "primary", b"ok")]


async def test_probing_composes_the_requested_path_under_base_path(ftp_server):
    """base_path 는 요청 경로를 대체하지 않고, 그 아래에 실제 CWD 가 이어 붙는다."""
    (ftp_server.root / "download" / "upload").mkdir(parents=True)
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/download", username=ftp_server.user
    )

    result = await driver.probe(config, ftp_server.password, path="/upload")

    assert result.connected is True


async def test_a_wrong_password_fails_without_leaking_the_connection(single_connection_ftp_server):
    """connect() 는 되고 login() 만 실패하는 경로에서 소켓이 안 닫히면 다음
    시도가 그 흔적 위에서 벌어진다.

    `ftp_server` 는 접속 수를 안 막아서 소켓이 안 닫혀 있어도 다음 접속이
    그냥 열린다. 그것으로는 이 경로를 잡지 못한다. `single_connection_ftp_server`
    는 같은 IP 에서 동시 접속을 하나로 막으므로, 실패한 접속을 안 닫으면
    바로 다음 접속이 실제로 거절된다.
    """
    ftp_server = single_connection_ftp_server
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )

    with pytest.raises(CollectFailure) as caught:
        async with driver.open_session(config, "wrong-password"):
            pass

    assert caught.value.code is CollectErrorCode.AUTH_FAILED

    (ftp_server.root / "after.csv").write_bytes(b"ok")
    made: list[tuple[str, str, bytes]] = []
    with _collecting(made) as open_sink:
        async with driver.open_session(config, ftp_server.password) as session:
            await session.copy_all("/after.csv", open_sink)
    assert made == [("after.csv", "primary", b"ok")]

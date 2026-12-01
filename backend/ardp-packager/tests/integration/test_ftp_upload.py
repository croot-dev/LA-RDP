"""테스트 안에서 띄운 FTP 서버로 업로드 규칙을 확인한다. pyftpdlib 가 없으면 skip 한다."""

from __future__ import annotations

import io
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("pyftpdlib")

from ardp_packager.publishing.destination import FtpTarget  # noqa: E402
from ardp_packager.publishing.ftp import DeliveryError, FtpUploader, SourceReadError  # noqa: E402
from pyftpdlib.authorizers import DummyAuthorizer  # noqa: E402
from pyftpdlib.handlers import FTPHandler  # noqa: E402
from pyftpdlib.servers import FTPServer  # noqa: E402

USER, PASSWORD = "data_user", "hunter2"  # noqa: S105  테스트용 고정 비밀번호
NAME = "81_7c1e9a02-0000-4000-8000-000000000000.tar.gz"
DATA = b"line1\nline2\r\n\x00\xff" * 1000  # 줄바꿈 변환이 일어나면 내용이 달라진다


@pytest.fixture()
def server(tmp_path: Path) -> Iterator[tuple[Path, int]]:
    root = tmp_path / "ftp"
    (root / "수신 폴더").mkdir(parents=True)
    (root / "readonly").mkdir()
    authorizer = DummyAuthorizer()
    # 이름 바꾸기 권한(f)을 뺀다. pure-ftpd 기본 이미지(-G)처럼 RNFR/RNTO 를 거부하는 서버다.
    authorizer.add_user(USER, PASSWORD, str(root), perm="elradmw")
    authorizer.override_perm(USER, str(root / "readonly"), perm="elr")
    handler = type("Handler", (FTPHandler,), {"authorizer": authorizer})
    ftp_server = FTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=ftp_server.serve_forever, daemon=True)
    thread.start()
    try:
        yield root, ftp_server.address[1]
    finally:
        ftp_server.close_all()
        thread.join(timeout=5)


def _target(port: int, base_path: str = "/수신 폴더", password: str = PASSWORD) -> FtpTarget:
    return FtpTarget("127.0.0.1", port, base_path, USER, password, True)


def test_upload_lands_under_the_final_name(server) -> None:
    root, port = server

    with FtpUploader(_target(port)) as up:
        up.put(NAME, io.BytesIO(DATA), len(DATA))

    folder = root / "수신 폴더"
    assert (folder / NAME).read_bytes() == DATA
    assert [p.name for p in folder.iterdir()] == [NAME]


def test_existing_file_is_replaced(server) -> None:
    root, port = server
    folder = root / "수신 폴더"
    (folder / NAME).write_bytes(b"old pack")
    (folder / f"{NAME}.sha256").write_bytes(b"old hash")

    with FtpUploader(_target(port)) as up:
        up.put(NAME, io.BytesIO(DATA), len(DATA))
        up.put(f"{NAME}.sha256", io.BytesIO(b"new hash\n"), 9)

    assert (folder / NAME).read_bytes() == DATA
    assert (folder / f"{NAME}.sha256").read_bytes() == b"new hash\n"


def test_size_mismatch_removes_the_bad_file(server) -> None:
    root, port = server
    folder = root / "수신 폴더"
    (folder / NAME).write_bytes(b"old pack")

    with FtpUploader(_target(port)) as up, pytest.raises(DeliveryError, match="전송 크기 불일치"):
        up.put(NAME, io.BytesIO(DATA), len(DATA) + 1)

    assert list(folder.iterdir()) == []


def test_source_failure_removes_the_partial_file(server) -> None:
    root, port = server

    class Broken(io.RawIOBase):
        def readable(self) -> bool:
            return True

        def read(self, size: int = -1) -> bytes:
            raise SourceReadError("S3 연결이 끊겼다")

    with FtpUploader(_target(port)) as up, pytest.raises(DeliveryError, match="입력 팩 읽기 실패"):
        up.put(NAME, Broken(), 10)

    assert list((root / "수신 폴더").iterdir()) == []


def test_wrong_password_is_an_auth_failure(server) -> None:
    _, port = server

    with pytest.raises(DeliveryError, match="목적지 인증 실패") as caught:
        with FtpUploader(_target(port, password="wrong-pw")):
            pass
    assert "wrong-pw" not in str(caught.value)


def test_missing_base_path_is_a_write_failure(server) -> None:
    root, port = server

    with pytest.raises(DeliveryError, match="목적지 쓰기 실패"):
        with FtpUploader(_target(port, base_path="/없는 폴더")):
            pass
    assert sorted(p.name for p in root.iterdir()) == ["readonly", "수신 폴더"]


def test_read_only_folder_is_a_write_failure(server) -> None:
    root, port = server

    with FtpUploader(_target(port, base_path="/readonly")) as up:
        with pytest.raises(DeliveryError, match="목적지 쓰기 실패"):
            up.put(NAME, io.BytesIO(DATA), len(DATA))
    assert list((root / "readonly").iterdir()) == []


def test_unreachable_server_is_a_connect_failure() -> None:
    with pytest.raises(DeliveryError, match="목적지 접속 실패"):
        with FtpUploader(_target(1), timeout=2):
            pass


def test_connection_stays_usable_after_a_source_failure(server) -> None:
    root, port = server

    class Broken(io.RawIOBase):
        def readable(self) -> bool:
            return True

        def read(self, size: int = -1) -> bytes:
            raise SourceReadError("S3 연결이 끊겼다")

    with FtpUploader(_target(port)) as up:
        with pytest.raises(DeliveryError):
            up.put(NAME, Broken(), 10)
        up.put(NAME, io.BytesIO(DATA), len(DATA))  # 응답이 밀리면 여기서 실패한다

    assert (root / "수신 폴더" / NAME).read_bytes() == DATA


def test_remove_deletes_a_file_and_ignores_a_missing_one(server) -> None:
    root, port = server
    folder = root / "수신 폴더"
    (folder / f"{NAME}.sha256").write_bytes(b"old hash")

    with FtpUploader(_target(port)) as up:
        up.remove(f"{NAME}.sha256")
        up.remove(f"{NAME}.sha256")  # 두 번째는 없는 파일이다

    assert list(folder.iterdir()) == []


def test_control_connection_uses_tcp_keepalive(server) -> None:
    import socket

    _, port = server

    with FtpUploader(_target(port)) as up:
        sock = up._connection().sock
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE) != 0


def test_failure_midway_removes_the_partial_file(server) -> None:
    root, port = server

    class Partial(io.RawIOBase):
        def __init__(self) -> None:
            self.calls = 0

        def readable(self) -> bool:
            return True

        def read(self, size: int = -1) -> bytes:
            self.calls += 1
            if self.calls > 2:
                raise SourceReadError("S3 연결이 도중에 끊겼다")
            return b"x" * 4096

    with FtpUploader(_target(port)) as up, pytest.raises(DeliveryError, match="입력 팩 읽기 실패"):
        up.put(NAME, Partial(), 100_000)

    assert list((root / "수신 폴더").iterdir()) == []

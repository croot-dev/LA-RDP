"""실제 FTP 서버를 테스트 안에서 띄운다.

가짜 구현을 쓰지 않는 이유가 있다. 가짜 구현 위에서 통과한 테스트는 그 가짜가
그렇게 동작한다는 것밖에 뜻하지
않는다. pyftpdlib 는 순수 파이썬이라 컨테이너보다 가볍다.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.handlers.ftp import control
from pyftpdlib.handlers.ftp.producers import FileProducer
from pyftpdlib.servers import FTPServer

FTP_USER = "data_user"
FTP_PASSWORD = "hunter2"  # noqa: S105 (테스트용 고정 비밀번호이며 실제 자격증명이 아니다)


@dataclass(frozen=True)
class FtpFixture:
    host: str
    port: int
    user: str
    password: str
    root: Path


@pytest.fixture()
def ftp_server(tmp_path: Path) -> Iterator[FtpFixture]:
    root = tmp_path / "ftp"
    root.mkdir()

    authorizer = DummyAuthorizer()
    authorizer.add_user(FTP_USER, FTP_PASSWORD, str(root), perm="elradfmw")

    handler = FTPHandler
    handler.authorizer = authorizer

    server = FTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield FtpFixture(
            host="127.0.0.1",
            port=server.address[1],
            user=FTP_USER,
            password=FTP_PASSWORD,
            root=root,
        )
    finally:
        server.close_all()
        thread.join(timeout=5)


class _AsciiConvertingProducer(FileProducer):
    """ASCII 모드면 운영체제와 관계없이 LF 를 CRLF 로 바꿔 보낸다."""

    def __init__(self, file, type):  # noqa: A002 (pyftpdlib 의 시그니처를 그대로 따른다)
        super().__init__(file, type)
        if type == "a":
            self._data_wrapper = self._posix_ascii_data_wrapper


@pytest.fixture()
def ascii_converting_ftp_server(
    ftp_server: FtpFixture, monkeypatch: pytest.MonkeyPatch
) -> FtpFixture:
    """ASCII 모드에서 줄바꿈을 변환하는 서버다. pure-ftpd 가 이렇게 동작한다.

    pyftpdlib 는 Windows 에서 변환하지 않으므로, 그대로 두면 운영체제에 따라 결과가 갈린다.
    """
    monkeypatch.setattr(control, "FileProducer", _AsciiConvertingProducer)
    return ftp_server


@pytest.fixture()
def single_connection_ftp_server(tmp_path: Path) -> Iterator[FtpFixture]:
    """접속 수를 1로 제한한 서버. **접속 누수 회귀 테스트만** 쓴다.

    `ftp_server` 는 `max_cons_per_ip` 를 안 걸어서, 소켓 하나가 안 닫힌 채
    남아 있어도 두 번째 접속이 그냥 열린다. 그 픽스처로는 누수 테스트가
    통과하든 말든 아무것도 증명하지 못한다. 이 픽스처는 같은 IP 에서 동시
    접속을 하나로 막아, 앞 접속이 안 닫혔으면 다음 접속이 실제로 거절된다.

    다른 테스트가 쓰는 `ftp_server` 는 그대로 둔다. 접속 수 제한을 거기 걸면
    그 테스트들의 동작이 바뀐다.
    """
    root = tmp_path / "ftp"
    root.mkdir()

    authorizer = DummyAuthorizer()
    authorizer.add_user(FTP_USER, FTP_PASSWORD, str(root), perm="elradfmw")

    handler = FTPHandler
    handler.authorizer = authorizer

    server = FTPServer(("127.0.0.1", 0), handler)
    server.max_cons_per_ip = 1
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield FtpFixture(
            host="127.0.0.1",
            port=server.address[1],
            user=FTP_USER,
            password=FTP_PASSWORD,
            root=root,
        )
    finally:
        server.close_all()
        thread.join(timeout=5)


@pytest.fixture()
def readonly_ftp_server(tmp_path: Path) -> Iterator[FtpFixture]:
    """읽기만 되는 서버. 쓰기 권한 검증이 실제로 권한을 보는지 여기서만 드러난다.

    `perm="elr"` 는 목록과 내려받기까지다. `w`(STOR)·`d`(DELE) 가 없어서 쓰기를
    시도하면 서버가 550 으로 거절한다. `ftp_server` 는 전 권한이라, 그것으로만
    확인하면 쓰기 검증을 통째로 지워도 테스트가 통과한다.
    """
    root = tmp_path / "ftp"
    root.mkdir()

    authorizer = DummyAuthorizer()
    authorizer.add_user(FTP_USER, FTP_PASSWORD, str(root), perm="elr")

    handler = FTPHandler
    handler.authorizer = authorizer

    server = FTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield FtpFixture(
            host="127.0.0.1",
            port=server.address[1],
            user=FTP_USER,
            password=FTP_PASSWORD,
            root=root,
        )
    finally:
        server.close_all()
        thread.join(timeout=5)


@pytest.fixture()
def open_ftp_server(tmp_path: Path) -> Iterator[FtpFixture]:
    """비밀번호를 따지지 않는 서버. **자격증명의 저장 규칙만 보는 테스트가 쓴다.**

    등록과 수정이 비밀번호가 바뀔 때 실제로 붙어 보기 때문에, 인증하는 서버
    위에서는 비밀번호를 지우거나 다른 값으로 바꾸는 것을 확인할 수 없다.
    접속이 먼저 막혀서 저장까지 가지 못한다. 익명 접속을 여는 것은 그 검사를
    비켜 가려는 것이 아니라, 비밀번호를 안 쓰는 원천이 실제로 있기 때문이다.
    """
    root = tmp_path / "ftp"
    root.mkdir()

    authorizer = DummyAuthorizer()
    authorizer.add_anonymous(str(root))

    handler = FTPHandler
    handler.authorizer = authorizer

    server = FTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield FtpFixture(
            host="127.0.0.1",
            port=server.address[1],
            user="anonymous",
            password=FTP_PASSWORD,
            root=root,
        )
    finally:
        server.close_all()
        thread.join(timeout=5)


@pytest.fixture()
def store_only_ftp_server(tmp_path: Path) -> Iterator[FtpFixture]:
    """쓰기는 되고 지우기는 안 되는 서버. 검증이 만든 파일을 눈으로 확인하려고 쓴다.

    `perm="elrw"` 에는 `d`(DELE) 가 없어서 검증용 임시 파일이 지워지지 않고 남는다.
    그래야 그 파일의 이름을 볼 수 있다. 이름이 중요한 이유는 pure-ftpd 가 점으로
    시작하는 파일의 쓰기를 553 으로 거절하기 때문이다.
    """
    root = tmp_path / "ftp"
    root.mkdir()

    authorizer = DummyAuthorizer()
    authorizer.add_user(FTP_USER, FTP_PASSWORD, str(root), perm="elrw")

    handler = FTPHandler
    handler.authorizer = authorizer

    server = FTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield FtpFixture(
            host="127.0.0.1",
            port=server.address[1],
            user=FTP_USER,
            password=FTP_PASSWORD,
            root=root,
        )
    finally:
        server.close_all()
        thread.join(timeout=5)

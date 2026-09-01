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

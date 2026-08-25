"""진짜 FTP 서버를 «테스트 안에서» 띄운다.

대역을 쓰지 않는 이유 — 대역 위의 초록은 「대역이 그렇게 행동한다」밖에 뜻하지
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
FTP_PASSWORD = "hunter2"  # noqa: S105 — 테스트용 고정 비밀번호다. 실제 자격증명이 아니다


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

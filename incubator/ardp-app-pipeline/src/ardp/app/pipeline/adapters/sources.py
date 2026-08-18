"""소스 드라이버 — ingest 가 원본을 읽는 곳.

`source_type` 이 path 의 «해석 방법»을 정한다. ftp·sftp·nas 는 경로,
s3 는 오브젝트 키, db 는 `스키마.테이블` 이다.

**`file` 말고는 구현하지 않았다.** 드라이버를 실제로 붙일 때 결정하기로
했고, 특히 `db` 는 "파일 하나"가 무엇인지부터 정의돼 있지 않다. 지금 컬럼과
코드를 미리 만들면 추측 설계가 된다.

거절은 조용하지 않다 — `UnsupportedSource` 로 그 자리에서 터진다.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Protocol

from .. import uri as uri_rules


class UnsupportedSource(RuntimeError):
    """드라이버가 없다. 「0건 수집」으로 넘어가지 않는다."""


class SourceNotFound(RuntimeError):
    """스캔 시점에는 있었는데 지금은 없다. 파일 단위 실패로 격리된다."""


class RootNotAllowed(RuntimeError):
    """허용 루트 밖이다 — 임의 경로 열람을 막는 경계다.

    커넥터가 같은 이름의 검사를 갖는 이유와 같다. root 를 고객이 정하는 구조에서
    화이트리스트가 없으면 그것은 임의 경로 열람과 같은 말이다.
    """


class SourceReader(Protocol):
    """원본 한 건을 연다. 목록을 훑는 것은 스캔의 일이지 여기가 아니다."""

    def open(self, path: str) -> Iterator[IO[bytes]]: ...


class LocalFileReader:
    """`file://` — 로컬 파일시스템 · NFS 마운트.

    `root` 밖의 경로는 거절한다. `..` 를 섞어도 `resolve()` 뒤에 걸린다.
    """

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()

    @contextmanager
    def open(self, path: str) -> Iterator[IO[bytes]]:
        target = (self._root / path.lstrip("/\\")).resolve()
        if not target.is_relative_to(self._root):
            raise RootNotAllowed(f"허용 루트 밖이다: {target} (root={self._root})")
        if not target.is_file():
            raise SourceNotFound(f"원본이 없다: {target}")
        with target.open("rb") as handle:
            yield handle


#: 아직 없는 드라이버. 있는 척하지 않고 이유를 들고 거절한다.
_NOT_YET = {
    "ftp": "FTP 드라이버 미구현 — 스레드마다 연결을 유지해야 한다",
    "sftp": "SFTP 드라이버 미구현",
    "nas": "NAS 드라이버 미구현 — 마운트해서 file:// 로 쓰는 편이 나을 수 있다",
    "s3": "S3 «소스» 드라이버 미구현 — 우리 스토리지의 s3:// 와 authority 의 뜻이 다르다",
    "db": "DB 소스는 「파일 하나」가 무엇인지부터 미정이다",
}


def open_source(source_type: str, config: dict) -> SourceReader:
    """커넥션 설정으로 드라이버를 만든다.

    `config` 는 `ardp.source_connection.config` 다 — Data Connector 소유이므로
    여기서 «읽기만» 한다.
    """
    if source_type == "file":
        root = config.get("root")
        if not root:
            raise UnsupportedSource("file 소스에 root 가 없다 — 허용 루트가 곧 보안 경계다")
        return LocalFileReader(root)
    if source_type in _NOT_YET:
        raise UnsupportedSource(_NOT_YET[source_type])
    raise UnsupportedSource(f"모르는 소스 종류: {source_type!r}")


def max_concurrency(config: dict, default: int) -> int:
    """소스마다 동시 세션 상한이 다르다 (FTP 3 · S3 32).

    런 하나가 커넥션 하나를 맡으므로(`per_connection`), 이 값이 곧 스레드풀 크기다.
    """
    value = config.get("max_concurrency")
    return int(value) if value else default


def path_of(source_uri: str) -> str:
    """드라이버에 넘길 값. URI 전체를 넘기면 안 된다."""
    return uri_rules.source_path(source_uri)


__all__ = [
    "LocalFileReader",
    "RootNotAllowed",
    "SourceNotFound",
    "SourceReader",
    "UnsupportedSource",
    "max_concurrency",
    "open_source",
    "path_of",
]

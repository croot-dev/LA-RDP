"""배포 목적지 — deliver 가 번들을 보내는 곳.

`job.dest_type` · `job.dest_config` 가 무엇을 쓸지 정한다.

**`file` 과 `s3` 말고는 구현하지 않았다.** 배포처 접속정보를 커넥션으로
관리할지, `job.dest_config` 에 직접 넣을지가 아직 정해지지 않았고, 그 결정에
따라 `delivered_uri` 의 authority 가 «커넥션 이름»이 될지 «호스트»가 될지
갈린다. 인증이 필요한 목적지를 지금 만들면 그 결정을 코드가 선점해 버린다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .. import uri as uri_rules
from .storage import ObjectStore


class UnsupportedDestination(RuntimeError):
    """목적지 드라이버가 없다. 「보냈다」로 넘어가지 않는다."""


class Destination(Protocol):
    def send(self, name: str, payload: bytes) -> str:
        """보내고 «실제로 쓴 위치»를 완전한 URI 로 돌려준다."""
        ...


class LocalDirectory:
    """`file` — 로컬 디렉터리 · 마운트된 공유 폴더."""

    def __init__(self, path: str | Path) -> None:
        self._root = Path(path)

    def send(self, name: str, payload: bytes) -> str:
        self._root.mkdir(parents=True, exist_ok=True)
        target = self._root / name
        target.write_bytes(payload)
        return target.resolve().as_uri()


class ObjectBucket:
    """`s3` — 고객이 지정한 버킷.

    authority 가 버킷이므로 `delivered_uri` 는 스토리지 URI 와 같은 형태가 된다.
    """

    def __init__(self, store: ObjectStore, bucket: str, prefix: str = "") -> None:
        self._store = store
        self._bucket = bucket
        self._prefix = prefix.strip("/")

    def send(self, name: str, payload: bytes) -> str:
        key = f"{self._prefix}/{name}" if self._prefix else name
        return self._store.put_bytes(uri_rules.build("s3", self._bucket, key), payload)


_NOT_YET = {
    "ftp": "FTP 목적지 미구현 — 접속정보를 어디 둘지 아직 안 정해졌다",
    "sftp": "SFTP 목적지 미구현 — 위와 같다",
    "nas": "NAS 목적지 미구현 — 마운트해서 file 로 쓰는 편이 나을 수 있다",
}


def open_destination(dest_type: str, config: dict, store: ObjectStore | None = None) -> Destination:
    if dest_type == "file":
        path = config.get("path")
        if not path:
            raise UnsupportedDestination("file 목적지에 path 가 없다")
        return LocalDirectory(path)

    if dest_type == "s3":
        bucket = config.get("bucket")
        if not bucket:
            raise UnsupportedDestination("s3 목적지에 bucket 이 없다")
        if store is None:
            raise UnsupportedDestination("s3 목적지에는 오브젝트 스토리지가 필요하다")
        return ObjectBucket(store, bucket, config.get("path", ""))

    if dest_type in _NOT_YET:
        raise UnsupportedDestination(_NOT_YET[dest_type])
    raise UnsupportedDestination(f"모르는 목적지 종류: {dest_type!r}")


__all__ = [
    "Destination",
    "LocalDirectory",
    "ObjectBucket",
    "UnsupportedDestination",
    "open_destination",
]

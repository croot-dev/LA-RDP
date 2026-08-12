"""object.filesystem — ObjectStorePort 의 한 구현. **인프라 없이 도는 산출물 저장소.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

── 왜 이것이 «개발용 가짜»가 아닌가 ────────────────────────────────
`ObjectStorePort` 는 키-값 저장소를 요구할 뿐 S3 를 요구하지 않는다.
파일시스템은 그 계약을 온전히 만족한다 — 단일 노드라는 제약이 있을 뿐이다.
단일 노드 제약은 `runner.inprocess` 의 제약과 정확히 겹치므로, 이 조합에서는
잃는 것이 없다. K8s 로 넘어가는 순간 러너와 저장소를 «같이» 바꾼다.

── 쓰기가 원자적인 이유 ────────────────────────────────────────────
임시 파일에 쓰고 rename 한다. 중간에 죽었을 때 «반쯤 쓰인 아티팩트»가 남으면
digest 검증이 실패하는 것이 아니라 «다음 실행이 그것을 읽는다». 그쪽이 더 나쁘다.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from ardp.autoconfigure import conditional_on_property

SCHEME = "file"


class FilesystemObjectStore:
    name = "filesystem"

    def __init__(self, root: Path, bucket: str) -> None:
        self._root = root.resolve()
        self._bucket = bucket
        (self._root / self._bucket).mkdir(parents=True, exist_ok=True)

    # ── 키 ↔ URI ─────────────────────────────────────────────────────
    def uri_for(self, key: str) -> str:
        return self._path(key).as_uri()

    def key_for(self, uri: str) -> str:
        parsed = urlparse(uri)
        if parsed.scheme != SCHEME:
            raise ValueError(f"{self.name}: 다룰 수 없는 URI 스킴 — {uri}")
        path = Path(unquote(parsed.path))
        if os.name == "nt" and path.as_posix().startswith("/"):
            path = Path(path.as_posix().lstrip("/"))
        return path.resolve().relative_to(self._root / self._bucket).as_posix()

    # ── 기본 버킷 ────────────────────────────────────────────────────
    def put_bytes(self, key: str, data: bytes) -> str:
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        staging = target.with_suffix(target.suffix + ".partial")
        staging.write_bytes(data)
        staging.replace(target)  # 원자적 교체 — 반쯤 쓰인 아티팩트를 남기지 않는다
        return target.as_uri()

    def get_bytes(self, key: str) -> bytes:
        target = self._path(key)
        if not target.exists():
            raise FileNotFoundError(f"{self.name}: 없는 키 — {key}")
        return target.read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    # ── 임의 버킷 ────────────────────────────────────────────────────
    def put(self, bucket: str, key: str, data: bytes) -> str:
        target = self._root / bucket / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target.as_uri()

    def get(self, uri: str) -> bytes:
        parsed = urlparse(uri)
        return Path(unquote(parsed.path)).read_bytes()

    def _path(self, key: str) -> Path:
        return self._root / self._bucket / key


@conditional_on_property("stores.object.binding", having_value="filesystem")
def autoconfigure(props: dict[str, Any]) -> FilesystemObjectStore:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    return FilesystemObjectStore(
        root=Path(str(props.get("root", ".ardp/objects"))),
        bucket=str(props.get("bucket", "ardp")),
    )

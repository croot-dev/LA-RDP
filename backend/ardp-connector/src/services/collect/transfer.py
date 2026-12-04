"""수집 run 1건을 원천에서 오브젝트 스토리지로 전송한다.

임시 파일 생성, SHA-256 계산, 업로드, 전송 오류 분류를 맡는다. 세션을 열고 닫는 것은 워커가
한다. `Session.copy_all` 이 낸 `CollectFailure` 는 처리하지 않고 호출자에게 그대로 전달한다.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import IO, NamedTuple
from uuid import uuid4

from botocore.exceptions import ConnectionError as BotoConnectionError
from botocore.exceptions import ReadTimeoutError

from src.domain import CollectRun
from src.drivers.base import Session, Sink
from src.enums import CollectErrorCode
from src.errors import CollectFailure
from src.storage import ObjectStore


class _Hashing:
    """파일에 쓰는 바이트로 SHA-256 해시와 크기를 함께 계산하는 출력 래퍼다.

    드라이버는 출력 객체의 `write` 만 호출하므로 파일 객체 대신 이 래퍼를 넘길 수 있다.
    """

    def __init__(self, fh: IO[bytes], on_progress: Callable[[], None] | None = None) -> None:
        self._fh = fh
        self._digest = hashlib.sha256()
        self._on_progress = on_progress
        self.size = 0

    def write(self, data: bytes) -> int:
        self._fh.write(data)
        self._digest.update(data)
        self.size += len(data)
        # 워커는 바이트가 기록된 시각으로 run 이 진행 중인지 판단한다. 드라이버에 따라 다른
        # 스레드에서 호출되므로 `on_progress` 는 dict 대입 하나만 해야 한다.
        if self._on_progress is not None:
            self._on_progress()
        return len(data)

    def hexdigest(self) -> str:
        return self._digest.hexdigest()


def _of_upload_exception(exc: Exception) -> CollectErrorCode:
    """업로드 중 발생한 스토리지 예외를 수집 오류 코드로 변환한다.

    연결 실패와 응답 읽기 시간 초과(`ReadTimeoutError`)는 재시도 대상인 `UNREACHABLE` 로 분류한다.
    연결된 뒤 거절되는 등 다시 보내도 결과가 같은 경우는 `STORAGE_FAILED` 다.
    """
    if isinstance(exc, BotoConnectionError | ReadTimeoutError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.STORAGE_FAILED


def _of_temp_file_exception(exc: OSError) -> CollectErrorCode:
    """커넥터 로컬 디스크의 임시 파일 I/O 예외를 수집 오류 코드로 변환한다.

    공간이나 할당량 부족은 공간이 생기면 성공할 수 있어 재시도 대상인 `DISK_FULL`, 그 밖의 원인은
    재시도하지 않는 `UNKNOWN` 이다.
    """
    if exc.errno in (errno.ENOSPC, errno.EDQUOT):
        return CollectErrorCode.DISK_FULL
    return CollectErrorCode.UNKNOWN


class Output(NamedTuple):
    """스토리지에 저장한 산출물 1개다. LINEAGE_INFO 의 `outputs[]` 항목 하나와 구조가 같다."""

    uri: str
    name: str
    bytes: int
    sha256: str
    role: str


async def transfer_one(
    session: Session,
    store: ObjectStore,
    run: CollectRun,
    *,
    output_prefix: str,
    temp_dir: Path,
    on_progress: Callable[[], None] | None = None,
) -> tuple[list[Output], str, dict[str, object]]:
    """run 1건을 원천에서 스토리지로 전송하고 산출물 목록, 원본 해시, 부가 정보를 반환한다.

    산출물마다 임시 파일에 쓰며 해시와 크기를 계산한 뒤 업로드한다. 반환 해시는 `primary` 산출물의
    해시라 Jira 처럼 조립한 산출물이면 원천 바이트의 해시가 아니다.
    """
    made: list[Output] = []

    @contextlib.asynccontextmanager
    async def open_sink(name: str, *, role: str = "artifact") -> AsyncIterator[Sink]:
        tmp = temp_dir / f"collect-{run.run_id}-{uuid4().hex[:8]}.tmp"
        try:
            try:
                with tmp.open("wb") as fh:
                    sink = _Hashing(fh, on_progress)
                    yield sink
            except OSError as exc:
                raise CollectFailure(_of_temp_file_exception(exc), str(exc)) from exc
            uri = output_prefix + name
            try:
                await store.upload(tmp, uri)
            except Exception as exc:  # noqa: BLE001 (boto3 예외를 수집 오류 코드로 감싼다)
                raise CollectFailure(_of_upload_exception(exc), str(exc)) from exc
            made.append(Output(uri, name, sink.size, f"sha256:{sink.hexdigest()}", role))
        finally:
            # 쓰기·업로드의 성공 여부와 관계없이 이 산출물의 임시 파일은 여기서 지운다.
            tmp.unlink(missing_ok=True)

    extra = await session.copy_all(run.source_path, open_sink)
    primary = next((o for o in made if o.role == "primary"), None)
    if primary is None:
        raise CollectFailure(CollectErrorCode.UNKNOWN, "드라이버가 primary 산출물을 내지 않았다")
    return made, primary.sha256, extra

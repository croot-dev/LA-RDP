"""전송 한 건. 원천에서 임시 파일로 받아 스토리지에 올린다.

세션은 여기서 만들지 않고 «받는다» — 세션이 죽었을 때 새로 여는 것은
워커의 일이다. 이 모듈이 할 일은 `Session.copy_to` 가 낸 `CollectFailure`
를 그대로 올려 보내는 것이지 되살리는 것이 아니다.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import IO

from botocore.exceptions import ConnectionError as BotoConnectionError
from botocore.exceptions import ReadTimeoutError

from connector.domain import CollectionItem
from connector.drivers.base import Session
from connector.enums import CollectErrorCode
from connector.errors import CollectFailure
from connector.storage import ObjectStore


class _Hashing:
    """파일에 쓰면서 같은 바이트로 해시와 크기를 센다.

    드라이버가 요구하는 것은 `write` 하나뿐이라 여기 끼워 넣을 수 있다.
    기존 `ardp-connector` 의 `service.py` 에 같은 것이 있고 근거도 같다.
    """

    def __init__(self, fh: IO[bytes]) -> None:
        self._fh = fh
        self._digest = hashlib.sha256()
        self.size = 0

    def write(self, data: bytes) -> int:
        self._fh.write(data)
        self._digest.update(data)
        self.size += len(data)
        return len(data)

    def hexdigest(self) -> str:
        return self._digest.hexdigest()


def _of_upload_exception(exc: Exception) -> CollectErrorCode:
    """스토리지 예외를 우리 분류로 옮긴다. 유형별 판별은 여기서 끝난다.

    **연결 자체가 안 되는 것만 재시도 대상이다.** `EndpointConnectionError`·
    `ConnectTimeoutError`·`ProxyConnectionError`(모두 botocore 의
    `ConnectionError` 하위)와 `ReadTimeoutError` 는 클라이언트가 서버로부터
    응답을 «아예 받지 못한» 경우다 — `ftp.py` 의 `ConnectionRefusedError` 가
    `UNREACHABLE` 인 것과 같은 자리다. 그 밖(`ClientError` 의 `NoSuchBucket`·
    `AccessDenied`, `output_uri` 형식 오류의 `ValueError` 등)은 «닿았는데
    거절당했다» 또는 «우리가 잘못 보냈다»이고, 다시 보내도 같은 결과라
    재시도 대상이 아니다.
    """
    if isinstance(exc, BotoConnectionError | ReadTimeoutError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.STORAGE_FAILED


async def transfer_one(
    session: Session,
    store: ObjectStore,
    item: CollectionItem,
    *,
    temp_dir: Path,
) -> tuple[int, str]:
    """항목 하나를 원천에서 스토리지로 옮긴다. 크기와 해시를 돌려준다.

    ── 해시를 «여기서» 계산하는 이유 ──────────────────────────────
    올린 뒤에 다시 읽어서 계산하면, 그 사이에 원천이 바뀐 경우 해시가
    «올린 것»이 아니라 «그다음 것»을 가리킨다. 계보의 뿌리가 되는 값이라
    원본을 손에 쥔 이 순간에만 정직하게 계산할 수 있다.

    ── 임시 파일을 거치는 이유 ────────────────────────────────────
    스트리밍으로 바로 올리는 것보다 디스크를 쓰지만, 어느 단계에서
    실패했는지가 명확하고 큰 파일의 멀티파트 업로드를 라이브러리가 처리한다.
    """
    tmp = temp_dir / f"collect-{item.ticket_id}.tmp"
    try:
        with tmp.open("wb") as fh:
            sink = _Hashing(fh)
            await session.copy_to(item.source_path, sink)
        try:
            await store.upload(tmp, item.output_uri)
        except Exception as exc:  # noqa: BLE001 — boto3 예외를 우리 분류로 감싼다
            raise CollectFailure(_of_upload_exception(exc), str(exc)) from exc
    finally:
        tmp.unlink(missing_ok=True)
    return sink.size, f"sha256:{sink.hexdigest()}"

"""봉인한 tar.gz를 목적지 FTP로 발행한다.

`publish()`는 다음 순서로 팩을 발행한다.

    1. 입력 확인    `input_uri`가 팩 이름 규칙에 맞는지 보고 S3에서 크기를 조회한다
    2. 목적지 해석  `job_connection_id`로 접속 정보를 읽어 FTP 목적지로 바꾼다 (`destination`)
    3. 전송        이전 `.sha256` 제거 → 팩 전송 → 새 `.sha256` 전송 (`ftp`)
    4. 기록        `published.json`을 발행 run 폴더에 남긴다

서비스는 `PublishFailed.code`를 실패 콜백의 `error_code`에 기록한다.
그 밖의 예외에는 `publish_failed`를 사용한다.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, BinaryIO, Protocol

from ..archive import digest_of
from ..db import ConnectionNotFound
from ..storage import Storage
from .destination import UnsupportedDestination, ftp_target
from .ftp import DeliveryError, FtpUploader, SourceReadError

_PACK = re.compile(r"^s3://.+/(?P<name>\d+_\d{14}\.tar\.gz)$")
_RECORD = "published.json"


class ConnectionSource(Protocol):
    """접속 유형, 설정, 인증 정보를 조회하는 인터페이스다.

    운영 환경에서는 `db.Database`를 사용한다.
    """

    def job_connection(self, job_connection_id: int) -> tuple[str, dict[str, Any], str | None]: ...


class PublishFailed(RuntimeError):
    """발행 실패. `code`가 콜백의 `error_code`, 메시지가 `error` 다."""

    def __init__(self, message: str, code: str = "publish_failed") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Published:
    """성공 콜백에 포함할 발행 결과. `record`에는 목적지에 전송한 팩의 정보를 담는다."""

    record_uri: str
    record: dict[str, Any]
    record_bytes: bytes
    steps: list[dict[str, Any]]
    #: 콜백 `destination`. 유형 · 접속 정보 · 경로이고 자격증명은 없다.
    destination: dict[str, str]


class _HashingReader:
    """S3 스트림을 읽으며 sha256을 계산한다. 읽기 실패는 `SourceReadError`로 바꾼다.

    팩을 한 번만 읽고, 그때 계산한 해시를 `.sha256`과 `published.json`에 쓴다.
    """

    def __init__(self, body: BinaryIO) -> None:
        self._body = body
        self._hash = hashlib.sha256()

    def read(self, size: int = -1) -> bytes:
        try:
            data = self._body.read(size)
        except Exception as exc:  # noqa: BLE001  어떤 읽기 오류든 입력 쪽 실패로 분류한다
            raise SourceReadError(f"{type(exc).__name__}: {exc}") from exc
        self._hash.update(data)
        return data

    @property
    def hexdigest(self) -> str:
        return self._hash.hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def publish(
    input_uri: str,
    output_uri: str,
    parameters: dict[str, Any],
    source: ConnectionSource,
    storage: Storage,
    *,
    clock: Callable[[], datetime] = _now,
    connect: Callable[..., Any] = FtpUploader,
    version: str = "unknown",
) -> Published:
    """`input_uri`의 tar.gz와 `.sha256`을 목적지에 올리고 `{output_uri}published.json`을 남긴다.

    `parameters.job_connection_id`는 정수여야 한다(불리언 제외). 목적지에 같은 이름이 있으면
    덮어쓴다. 전송이 실패하면 `published.json`을 쓰지 않는다.

    Raises:
        PublishFailed: 입력 · 접속 정보 · 전송 실패. 메시지가 콜백 사유다. `code`는
            `pack_not_found` · `connection_not_found` · `unsupported_destination` ·
            `delivery_failed` 중 하나다.
    """
    match = _PACK.match(input_uri)
    if not match:
        raise PublishFailed(f"입력 팩 없음: tar.gz 가 아니다: {input_uri}", "pack_not_found")
    name = match["name"]
    try:
        size = storage.size(input_uri)
    except Exception as exc:  # noqa: BLE001
        raise PublishFailed(
            f"입력 팩 없음: {input_uri}: {type(exc).__name__}", "pack_not_found"
        ) from exc

    connection_id = parameters.get("job_connection_id")
    if not isinstance(connection_id, int) or isinstance(connection_id, bool):
        raise PublishFailed(
            "목적지 접속 정보 없음: parameters.job_connection_id 가 없다", "connection_not_found"
        )
    try:
        connection_type, config, secret = source.job_connection(connection_id)
    except ConnectionNotFound as exc:
        raise PublishFailed(f"목적지 접속 정보 없음: {exc}", "connection_not_found") from exc
    try:
        target = ftp_target(connection_type, config, secret)
    except UnsupportedDestination as exc:
        raise PublishFailed(f"지원하지 않는 목적지: {exc}", "unsupported_destination") from exc

    connect_started = clock()
    try:
        with connect(target) as uploader:
            upload_started = clock()
            # .sha256은 목적지에 팩 전송이 끝났다고 알리는 신호다. 이전 발행의 .sha256이 남아
            # 있으면 tar.gz를 바꾸는 동안에도 완성 신호로 보이므로 팩보다 먼저 지운다.
            uploader.remove(f"{name}.sha256")
            with closing(storage.open(input_uri)) as pack_stream:
                hashing_reader = _HashingReader(pack_stream)
                uploader.put(name, hashing_reader, size)
            # 팩을 다 보낸 뒤에 올린다. 이 파일이 생기는 순간이 전송 완료다
            checksum_line = f"{hashing_reader.hexdigest}  {name}\n".encode()
            uploader.put(f"{name}.sha256", io.BytesIO(checksum_line), len(checksum_line))
            delivered_at = clock()
    except DeliveryError as exc:
        raise PublishFailed(str(exc), "delivery_failed") from exc

    record = {
        "pack_uri": input_uri,
        "destination": f"{target.display}/{name}",
        "job_connection_id": connection_id,
        "bytes": size,
        "sha256": f"sha256:{hashing_reader.hexdigest}",
        "delivered_at": delivered_at.isoformat(timespec="seconds"),
    }
    record_bytes = json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8")
    record_uri = output_uri + _RECORD
    # 목적지에 완료 신호까지 보낸 뒤에만 기록한다
    storage.put(record_uri, record_bytes)
    tool = f"ardp-packager/{version}"
    steps = [
        _step("connect_destination", tool, connect_started, upload_started),
        _step("upload_bundle", tool, upload_started, delivered_at),
    ]
    destination = {
        "type": connection_type,
        "connection_info": target.connection_info,
        "path": target.path_of(name),
    }
    return Published(record_uri, record, record_bytes, steps, destination)


def publish_status(published: Published) -> str:
    """콜백 `status_msg` (LINEAGE_INFO)."""
    record = published.record
    return json.dumps(
        {
            "outputs": [
                {
                    "uri": published.record_uri,
                    "name": _RECORD,
                    "bytes": len(published.record_bytes),
                    "sha256": digest_of(published.record_bytes),
                    "role": "primary",
                }
            ],
            "inputs": [
                {"uri": record["pack_uri"], "bytes": record["bytes"], "sha256": record["sha256"]}
            ],
            "steps": published.steps,
            "destination": published.destination,
        },
        ensure_ascii=False,
    )


def _step(name: str, tool: str, started: datetime, ended: datetime) -> dict[str, Any]:
    return {
        "name": name,
        "tool": tool,
        "started_at": started.isoformat(timespec="seconds"),
        "ended_at": ended.isoformat(timespec="seconds"),
    }


__all__ = ["ConnectionSource", "PublishFailed", "Published", "publish", "publish_status"]

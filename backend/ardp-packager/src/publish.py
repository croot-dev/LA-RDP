"""발행. 봉인한 tar.gz 를 목적지 FTP 로 보낸다 (발행 설계서 §4)."""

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

from .archive import digest_of
from .db import ConnectionNotFound
from .destination import UnsupportedDestination, ftp_target
from .ftp import DeliveryError, FtpUploader, SourceReadError
from .storage import Storage

_PACK = re.compile(r"^s3://.+/(?P<name>\d+_\d{14}\.tar\.gz)$")
_RECORD = "published.json"


class ConnectionSource(Protocol):
    def job_connection(self, job_connection_id: int) -> tuple[str, dict[str, Any], str | None]: ...


class PublishFailed(RuntimeError):
    """발행 실패. `code` 가 콜백의 `error_code`, 메시지가 `error` 다."""

    def __init__(self, message: str, code: str = "publish_failed") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Published:
    record_uri: str
    record: dict[str, Any]
    record_bytes: bytes
    steps: list[dict[str, Any]]
    #: 콜백 `destination`. 유형 · 접속 정보 · 경로이고 자격증명은 없다.
    destination: dict[str, str]


class _HashingSource:
    """S3 스트림을 읽으며 sha256 을 계산한다. 읽기 실패는 `SourceReadError` 로 바꾼다."""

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
    """입력 tar.gz 와 `.sha256` 을 목적지에 올리고 `published.json` 을 남긴다.

    Raises:
        PublishFailed: 입력 · 접속 정보 · 전송 실패. 메시지가 콜백 사유다.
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
            # 이전 .sha256 이 남아 있으면 tar.gz 를 바꾸는 동안 완성 신호로 보인다. 먼저 지운다.
            uploader.remove(f"{name}.sha256")
            with closing(storage.open(input_uri)) as body:
                reader = _HashingSource(body)
                uploader.put(name, reader, size)
            line = f"{reader.hexdigest}  {name}\n".encode()
            uploader.put(f"{name}.sha256", io.BytesIO(line), len(line))
            done = clock()
    except DeliveryError as exc:
        raise PublishFailed(str(exc), "delivery_failed") from exc

    record = {
        "pack_uri": input_uri,
        "destination": f"{target.display}/{name}",
        "job_connection_id": connection_id,
        "bytes": size,
        "sha256": f"sha256:{reader.hexdigest}",
        "delivered_at": done.isoformat(timespec="seconds"),
    }
    record_bytes = json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8")
    record_uri = output_uri + _RECORD
    storage.put(record_uri, record_bytes)
    tool = f"ardp-packager/{version}"
    steps = [
        _step("connect_destination", tool, connect_started, upload_started),
        _step("upload_bundle", tool, upload_started, done),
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

"""오브젝트 스토리지(`s3://bucket/key`) 읽기 · 쓰기.

boto3 import 와 클라이언트 생성은 이 파일에서만. 스냅샷 · 제안 가져오기는 `Storage`
프로토콜만 알고, 테스트는 메모리 구현으로 대체.
"""

from __future__ import annotations

from typing import Any, Protocol

from .settings import GovernanceSettings


class Storage(Protocol):
    """스냅샷 · 제안 가져오기가 쓰는 저장소 인터페이스."""

    def put(self, uri: str, data: bytes, content_type: str) -> None: ...

    def get(self, uri: str) -> bytes | None:
        """URI 의 바이트. 없으면 예외 대신 `None`."""
        ...


def split(uri: str) -> tuple[str, str]:
    """`s3://bucket/key` → `(bucket, key)`.

    다른 스킴이나 버킷 · 키 누락은 `ValueError` (interface.md §2.2).
    """
    if not uri.startswith("s3://"):
        raise ValueError(f"s3 URI 가 아니다: {uri!r}")
    bucket, _, key = uri[len("s3://") :].partition("/")
    if not bucket or not key:
        raise ValueError(f"버킷이나 키가 없다: {uri!r}")
    return bucket, key


def create_s3_client(settings: GovernanceSettings) -> Any:
    """S3 클라이언트. 스냅샷 · 제안 가져오기 · GD 업로드가 공유.

    SeaweedFS 가 버킷을 경로로 받으므로 경로 방식 주소(`addressing_style=path`) 사용.
    """
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint or None,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
        config=Config(s3={"addressing_style": "path"}),
    )


class S3Storage:
    """`Storage` 의 S3 구현. `ARDP_S3_ENDPOINT` 가 비면 생성 시 `ValueError`."""

    def __init__(self, settings: GovernanceSettings) -> None:
        if not settings.s3_endpoint:
            raise ValueError("ARDP_S3_ENDPOINT 가 비어 있다 — 스냅샷을 쓸 곳이 없다")
        self._client = create_s3_client(settings)

    def put(self, uri: str, data: bytes, content_type: str) -> None:
        bucket, key = split(uri)
        self._client.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)

    def get(self, uri: str) -> bytes | None:
        bucket, key = split(uri)
        try:
            return self._client.get_object(Bucket=bucket, Key=key)["Body"].read()
        except self._client.exceptions.NoSuchKey:
            return None

    def check(self, bucket: str) -> None:
        """버킷 접근 확인. `doctor` 전용."""
        self._client.head_bucket(Bucket=bucket)


__all__ = ["S3Storage", "Storage", "split"]

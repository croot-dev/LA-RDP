"""오브젝트 스토리지 읽기 · 쓰기. `s3://bucket/key` 에 바이트를 놓고 읽는다.

boto3 는 이 파일에서만 부른다. 스냅샷 로직은 `Storage` 프로토콜만 알고,
테스트는 메모리 구현을 쓴다.
"""

from __future__ import annotations

from typing import Any, Protocol

from .settings import GovernanceSettings


class Storage(Protocol):
    def put(self, uri: str, data: bytes, content_type: str) -> None: ...

    def get(self, uri: str) -> bytes | None:
        """그 자리의 바이트. 없으면 `None` — 「없다」는 오류가 아니다."""
        ...


def split(uri: str) -> tuple[str, str]:
    """`s3://bucket/key` → `(bucket, key)`. 다른 스킴은 거절한다 (interface.md §2.2)."""
    if not uri.startswith("s3://"):
        raise ValueError(f"s3 URI 가 아니다: {uri!r}")
    bucket, _, key = uri[len("s3://") :].partition("/")
    if not bucket or not key:
        raise ValueError(f"버킷이나 키가 없다: {uri!r}")
    return bucket, key


def create_s3_client(settings: GovernanceSettings) -> Any:
    """Shared S3 connection settings for snapshots and knowledge build artifacts."""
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
    """S3 게이트웨이에 직접 쓴다. SeaweedFS 는 버킷을 경로로 받는다."""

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
        """버킷에 닿는가. `doctor` 전용."""
        self._client.head_bucket(Bucket=bucket)


__all__ = ["S3Storage", "Storage", "split"]

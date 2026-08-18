"""오브젝트 스토리지 — S3 호환 (개발은 SeaweedFS).

우리가 쓰는 것은 «S3 API» 이지 특정 제품이 아니다. 그래서 바뀌는 것은 `.env` 의
접속 정보뿐이고 코드는 그대로다.

URI 를 그대로 받고 그대로 돌려준다. `uri.py` 가 버킷을 설정에서 조립하지
않기로 한 규칙을 따라, 이 어댑터도 「버킷 + 키」가 아니라 URI 로 말한다.
"""

from __future__ import annotations

from typing import IO

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from .. import uri as uri_rules
from ..settings import S3Settings


class ObjectStore:
    def __init__(self, settings: S3Settings) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key or None,
            aws_secret_access_key=settings.s3_secret_key or None,
            region_name=settings.s3_region,
            #: SeaweedFS 는 virtual-host 스타일 주소를 모른다.
            config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 3}),
        )

    # ── 쓰기 ─────────────────────────────────────────────────────────

    def put_stream(self, target: str, stream: IO[bytes]) -> str:
        """스트림을 그대로 올린다. 수십 MB 를 메모리에 다 들지 않는다."""
        location = uri_rules.parse(target)
        self._client.upload_fileobj(stream, location.bucket, location.key)
        return target

    def put_bytes(self, target: str, payload: bytes) -> str:
        location = uri_rules.parse(target)
        self._client.put_object(Bucket=location.bucket, Key=location.key, Body=payload)
        return target

    # ── 읽기 ─────────────────────────────────────────────────────────

    def get_bytes(self, source: str) -> bytes:
        location = uri_rules.parse(source)
        response = self._client.get_object(Bucket=location.bucket, Key=location.key)
        return response["Body"].read()

    def exists(self, target: str) -> bool:
        """키가 내용 해시 기반이라, 있으면 «그때 그것»이다. 재업로드를 건너뛴다."""
        location = uri_rules.parse(target)
        try:
            self._client.head_object(Bucket=location.bucket, Key=location.key)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise
        return True

    # ── 준비 ─────────────────────────────────────────────────────────

    def ensure_bucket(self, bucket: str) -> None:
        try:
            self._client.head_bucket(Bucket=bucket)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchBucket", "NotFound"}:
                self._client.create_bucket(Bucket=bucket)
            else:
                raise


__all__ = ["ObjectStore"]

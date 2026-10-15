"""산출물 저장소(S3) — 다운로드용 Presigned URL 발급과, 판 스냅샷의 서버 쪽 복사.

존재 확인은 `s3_endpoint`, 서명은 `s3_presigned_url_host` 로 수행. 서명에 호스트가 포함되어 분리.
"""

from __future__ import annotations

from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from . import uri
from .settings import OrchestratorSettings


class Store(Protocol):
    def exists(self, bucket: str, key: str) -> bool: ...

    def download_url(self, bucket: str, key: str, expires_in: int) -> str: ...


class ObjectStore:
    def __init__(self, config: OrchestratorSettings) -> None:
        self._config = config

    def _client(self, endpoint: str) -> Any:
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=self._config.s3_access_key,
            aws_secret_access_key=self._config.s3_secret_key,
            region_name=self._config.s3_region,
            # SeaweedFS 는 버킷을 호스트가 아닌 경로(`/{bucket}/{key}`)로 받음.
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def exists(self, bucket: str, key: str) -> bool:
        try:
            self._client(self._config.s3_endpoint).head_object(Bucket=bucket, Key=key)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise
        return True

    def check(self, bucket: str) -> None:
        """버킷 접속 확인. `doctor` 전용."""
        self._client(self._config.s3_endpoint).head_bucket(Bucket=bucket)

    def copy(self, source_uri: str, target_uri: str) -> None:
        """서버 쪽 복사 — 내용을 받아 오지 않는다.

        **오케스트레이터가 S3 에 쓰는 유일한 자리다.** 판 스냅샷(gov.json)을 의미 분석
        run 폴더로 옮길 때만 쓴다 (`external._deliver_policy`). 내용을 만들거나 고치지
        않는다 — 만드는 것은 governance 이고, 같은 원본을 같은 자리에 다시 복사해도 결과가 같다.
        """
        source, target = uri.parse(source_uri), uri.parse(target_uri)
        self._client(self._config.s3_endpoint).copy_object(
            Bucket=target.bucket,
            Key=target.key,
            CopySource={"Bucket": source.bucket, "Key": source.key},
        )

    def download_url(self, bucket: str, key: str, expires_in: int) -> str:
        return self._client(self._config.s3_presigned_url_host).generate_presigned_url(
            "get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=expires_in
        )


__all__ = ["ObjectStore", "Store"]

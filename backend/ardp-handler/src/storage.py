"""산출물 저장소(S3) — 다운로드용 Presigned URL 발급, 판 스냅샷의 서버 쪽 복사, 덮어쓰기 뒤 정리.

존재 확인은 `s3_endpoint`, 서명은 `s3_presigned_url_host` 로 수행. 서명에 호스트가 포함되어 분리.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from . import uri
from .settings import OrchestratorSettings


class Store(Protocol):
    def block_count(self, bucket: str, key: str) -> int | None: ...

    def exists(self, bucket: str, key: str) -> bool: ...

    def download_url(self, bucket: str, key: str, expires_in: int) -> str: ...


class ObjectStore:
    def block_count(self, bucket: str, key: str) -> int | None:
        """추출 검증 보고서의 `totals.blocks`. 보고서가 없거나 값이 이상하면 `None`."""
        try:
            response = self._client(self._config.s3_endpoint).get_object(Bucket=bucket, Key=key)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise
        body = response["Body"]
        try:
            report = json.loads(body.read())
        finally:
            body.close()
        totals = report.get("totals") if isinstance(report, dict) else None
        count = totals.get("blocks") if isinstance(totals, dict) else None
        return count if type(count) is int and count >= 0 else None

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

        **오케스트레이터가 S3 에 쓰는 유일한 자리다.** 두 가지만 옮긴다 — 판 스냅샷(gov.json)을
        의미 분석 run 폴더로(`external._deliver_policy`), 의미 분석의 제안 묶음(candidates.json)을
        제안 가져오기 run 폴더로(`external._deliver_candidates`). 내용을 만들거나 고치지 않는다 —
        같은 원본을 같은 자리에 다시 복사해도 결과가 같다.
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

    def prune_older_than(
        self, prefix_uri: str, *, before: datetime, keep: frozenset[str] = frozenset()
    ) -> int:
        """`prefix_uri` 밑에서 `before` 보다 먼저 쓴 객체를 지운다. 지운 수.

        **덮어쓰기의 뒤처리다** (설계 0008 §4.2). 같은 run 을 다시 돌리면 같은 폴더에 쓰는데,
        컴포넌트가 다른 이름으로 썼으면 옛 파일이 남아 봉인이 둘 다 팩에 넣는다. 성공 콜백을
        받은 «뒤»에만 부른다 — 미리 지우면 새 시도가 실패했을 때 옛 결과까지 잃는다.
        `keep` 은 파일 이름(마지막 칸)으로 뺄 것 — 판(gov.json)이 그것이다.
        """
        return self._prune(prefix_uri, lambda at: at < before, keep)

    def prune_newer_than(
        self, prefix_uri: str, *, after: datetime, keep: frozenset[str] = frozenset()
    ) -> int:
        """`prefix_uri` 밑에서 `after` 뒤에 쓴 객체를 지운다 — 취소한 run 이 늦게 쓴 결과 (021)."""
        return self._prune(prefix_uri, lambda at: at > after, keep)

    def _prune(self, prefix_uri: str, stale_if: Any, keep: frozenset[str]) -> int:
        target = uri.parse(prefix_uri)
        client = self._client(self._config.s3_endpoint)
        stale: list[dict[str, str]] = []
        for page in client.get_paginator("list_objects_v2").paginate(
            Bucket=target.bucket, Prefix=target.key
        ):
            for item in page.get("Contents", []):
                name = item["Key"].rsplit("/", 1)[-1]
                if name not in keep and stale_if(item["LastModified"]):
                    stale.append({"Key": item["Key"]})
        for start in range(0, len(stale), 1000):
            client.delete_objects(
                Bucket=target.bucket, Delete={"Objects": stale[start : start + 1000], "Quiet": True}
            )
        return len(stale)


__all__ = ["ObjectStore", "Store"]

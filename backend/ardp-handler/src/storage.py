"""산출물 저장소(S3) 접근. 다운로드 URL 발급, 서버 쪽 복사, 덮어쓰기 후 정리.

조회 · 복사 · 삭제는 `s3_endpoint`, Presigned URL 서명은 `s3_presigned_url_host` 사용.
서명에 호스트가 포함되므로 브라우저가 접속할 주소로 서명해야 하기 때문.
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
    """API 가 쓰는 저장소 인터페이스. 테스트는 가짜 구현으로 대체."""

    def block_count(self, bucket: str, key: str) -> int | None: ...

    def exists(self, bucket: str, key: str) -> bool: ...

    def download_url(self, bucket: str, key: str, expires_in: int) -> str: ...


class ObjectStore:
    """S3 호환 저장소(SeaweedFS) 클라이언트. 호출마다 boto3 클라이언트를 새로 생성."""

    def block_count(self, bucket: str, key: str) -> int | None:
        """추출 검증 보고서의 `totals.blocks`. 보고서가 없거나 음이 아닌 정수가 아니면 `None`."""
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
            # SeaweedFS 는 버킷을 호스트가 아닌 경로(`/{bucket}/{key}`)로 받기 때문.
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def exists(self, bucket: str, key: str) -> bool:
        """객체 존재 여부. 404 외의 오류는 그대로 전파."""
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
        """서버 쪽 복사. 내용을 내려받지 않음.

        handler 가 S3 에 객체를 쓰는 유일한 자리. 판 스냅샷(gov.json)을 의미 분석 run 폴더로
        (`external._deliver_policy`), 후보 묶음(candidates.json)을 제안 가져오기 run 폴더로
        (`external._deliver_candidates`) 옮길 때만 사용. 내용을 만들거나 고치지 않아 같은
        복사를 반복해도 결과 동일.
        """
        source, target = uri.parse(source_uri), uri.parse(target_uri)
        self._client(self._config.s3_endpoint).copy_object(
            Bucket=target.bucket,
            Key=target.key,
            CopySource={"Bucket": source.bucket, "Key": source.key},
        )

    def download_url(self, bucket: str, key: str, expires_in: int) -> str:
        """`expires_in` 초 동안 유효한 다운로드용 Presigned URL."""
        return self._client(self._config.s3_presigned_url_host).generate_presigned_url(
            "get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=expires_in
        )

    def prune_older_than(
        self, prefix_uri: str, *, before: datetime, keep: frozenset[str] = frozenset()
    ) -> int:
        """`prefix_uri` 아래에서 `before` 이전에 쓴 객체 삭제. 삭제 건수 반환.

        덮어쓰기의 후처리(docs/design/0008 §4.2). 같은 run 을 다시 돌리면 같은 폴더에 쓰는데,
        컴포넌트가 다른 파일 이름으로 쓰면 옛 파일이 남아 봉인 단계가 둘 다 팩에 넣기 때문.
        성공 콜백 이후에만 호출. 미리 지우면 새 시도가 실패했을 때 옛 결과까지 잃음.

        `keep` 은 삭제에서 제외할 파일 이름(경로 마지막 부분). 판 스냅샷(gov.json)이 대상.
        """
        return self._prune(prefix_uri, lambda at: at < before, keep)

    def prune_newer_than(
        self, prefix_uri: str, *, after: datetime, keep: frozenset[str] = frozenset()
    ) -> int:
        """`prefix_uri` 아래에서 `after` 이후에 쓴 객체 삭제. 삭제 건수 반환.

        취소한 run 이 늦게 쓴 결과 정리용(ddl/021). `keep` 은 `prune_older_than` 과 같음.
        """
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
        # `delete_objects` 는 요청당 최대 1000개라 나눠서 삭제.
        for start in range(0, len(stale), 1000):
            client.delete_objects(
                Bucket=target.bucket, Delete={"Objects": stale[start : start + 1000], "Quiet": True}
            )
        return len(stale)


__all__ = ["ObjectStore", "Store"]

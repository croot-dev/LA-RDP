"""오브젝트 스토리지에 산출물 파일을 올린다. boto3 는 blocking 이라 `asyncio.to_thread` 로 호출한다.

업로드 버킷은 설정이 아니라 `output_uri`(`s3://버킷/키`)에서 읽는다. 설정에도 두면 두 값이 다를 때
어느 쪽이 쓰이는지 코드를 실행해 봐야 알 수 있기 때문이다.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import boto3
from botocore.client import Config

from src.config import Settings

SCHEME = "s3://"


def parse_s3_uri(uri: str) -> tuple[str, str]:
    """`s3://버킷/키` 를 버킷과 키로 나눈다.

    형식이 맞지 않으면 `ValueError` 를 낸다. 기본 버킷으로 대신 쓰면 다른 run 의 산출물 위치에
    쓰고도 성공한 것처럼 보이기 때문이다.
    """
    if not uri.startswith(SCHEME):
        raise ValueError(f"{uri!r}: s3:// 로 시작해야 한다")
    bucket, _, key = uri[len(SCHEME) :].partition("/")
    if not bucket or not key:
        raise ValueError(f"{uri!r}: 버킷과 키가 모두 있어야 한다")
    return bucket, key


class ObjectStore:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: Any = None

    def is_configured(self) -> bool:
        return bool(self._settings.s3_endpoint)

    def _ensure_client(self) -> Any:
        """path-style 주소를 쓰는 S3 클라이언트를 처음 호출할 때 만든다.

        boto3 기본값인 virtual-host 스타일은 SeaweedFS 와 사내 MinIO 에서 버킷 이름이 DNS 로 풀리지
        않아, 연결은 되지만 자격증명 문제처럼 보이는 오류가 난다.
        """
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=self._settings.s3_endpoint,
                aws_access_key_id=self._settings.s3_access_key or None,
                aws_secret_access_key=self._settings.s3_secret_key or None,
                region_name=self._settings.s3_region,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                    retries={"max_attempts": 3, "mode": "standard"},
                ),
            )
        return self._client

    async def list_buckets(self) -> list[str]:
        """엔드포인트에 연결할 수 있는지 확인하고 버킷 이름 목록을 반환한다.

        botocore 예외를 감싸지 않고 그대로 낸다. 호출자(`doctor`)가 연결 실패와 연결 후 거절을
        예외 타입으로 구분해야 하기 때문이다.
        """
        client = self._ensure_client()

        def _list() -> list[str]:
            found = client.list_buckets().get("Buckets", [])
            return [str(bucket["Name"]) for bucket in found]

        return await asyncio.to_thread(_list)

    def upload_sync(self, local_path: Path, output_uri: str) -> None:
        """파일을 blocking 방식으로 업로드한다. `upload` 가 `asyncio.to_thread` 로 호출한다.

        큰 파일은 `upload_fileobj` 가 멀티파트로 나눠 올린다.
        """
        bucket, key = parse_s3_uri(output_uri)
        with local_path.open("rb") as fh:
            self._ensure_client().upload_fileobj(fh, bucket, key)

    async def upload(self, local_path: Path, output_uri: str) -> None:
        """파일 하나를 업로드한다. 이벤트 루프를 막지 않도록 작업 스레드에서 실행한다."""
        await asyncio.to_thread(self.upload_sync, local_path, output_uri)

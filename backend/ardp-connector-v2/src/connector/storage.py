"""오브젝트 스토리지에 파일을 올립니다.

boto3 는 blocking 이라 asyncio.to_thread 로 감쌉니다. FTP 드라이버가
ftplib 을 그렇게 다루는 것과 같습니다.

버킷 이름을 설정에 두지 않습니다. output_uri 가 s3://버킷/키 형태로 오므로
그 안에 이미 있습니다. 설정에 또 두면 둘이 어긋났을 때 어느 쪽이 이기는지
실행해 봐야 알게 됩니다.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import boto3
from botocore.client import Config

from connector.config import Settings

SCHEME = "s3://"


def parse_s3_uri(uri: str) -> tuple[str, str]:
    """`s3://버킷/키` 를 둘로 나눕니다.

    형식이 아니면 ValueError 를 냅니다. 조용히 기본 버킷으로 넘어가면
    다른 실행의 산출물 자리에 쓰고도 성공한 것처럼 보입니다.
    """
    if not uri.startswith(SCHEME):
        raise ValueError(f"{uri!r}: s3:// 로 시작해야 한다")
    bucket, _, key = uri[len(SCHEME) :].partition("/")
    if not bucket or not key:
        raise ValueError(f"{uri!r}: 버킷과 키가 모두 있어야 한다")
    return bucket, key


def from_http(url: str, filer_base: str) -> str:
    """오케스트레이터가 준 HTTP 주소를 `s3://버킷/키` 로 접는다.

    `filer_base` 는 `http://seaweedfs:8888/buckets` 형태로 버킷 위까지다. 그 뿌리를
    벗어난 주소는 ValueError 다. 뿌리가 다르면 어느 스토리지인지 모른다.
    """
    base = filer_base.rstrip("/")
    if not url.startswith(base + "/"):
        raise ValueError(f"{url!r}: 스토리지 뿌리 {base!r} 아래가 아니다")
    rest = url[len(base) + 1 :]
    bucket, _, key = rest.partition("/")
    if not bucket or not key:
        raise ValueError(f"{url!r}: 버킷과 키가 모두 있어야 한다")
    return f"{SCHEME}{bucket}/{key}"


def to_http(uri: str, filer_base: str) -> str:
    """`s3://버킷/키` 를 콜백에 실을 HTTP 주소로 편다. `from_http` 의 반대다."""
    bucket, key = parse_s3_uri(uri)
    return f"{filer_base.rstrip('/')}/{bucket}/{key}"


class ObjectStore:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: Any = None

    def is_configured(self) -> bool:
        return bool(self._settings.s3_endpoint)

    def _ensure_client(self) -> Any:
        """path-style 을 강제한다.

        boto3 기본값은 virtual-host 스타일(http://버킷.호스트/)이다.
        SeaweedFS 도 사내 MinIO 도 그 이름을 DNS 로 풀지 못한다. 기본값
        그대로 두면 연결은 되는데 버킷을 못 찾는 형태로 실패하고, 그
        메시지는 자격증명 문제처럼 보인다.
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
        """엔드포인트에 닿는지 확인하고 버킷 이름을 돌려준다.

        **예외를 감싸지 않는다.** 호출하는 쪽이 연결하지 못한 경우와 연결은
        됐지만 거절당한 경우를 구분해서 보여줘야 하는데, 그 구분은 botocore 예외
        타입에만 있기 때문이다. `services/collect.py` 의 `_of_upload_exception` 이
        재시도 여부를 가르는 기준과 같다. 여기서 한 번 감싸면 그 정보가
        문자열이 되어 `doctor` 가 다시 파싱해야 한다.
        """
        client = self._ensure_client()

        def _list() -> list[str]:
            found = client.list_buckets().get("Buckets", [])
            return [str(bucket["Name"]) for bucket in found]

        return await asyncio.to_thread(_list)

    async def upload(self, local_path: Path, output_uri: str) -> None:
        """파일 하나를 올립니다.

        upload_fileobj 가 큰 파일을 알아서 멀티파트로 나눠 올립니다.
        읽어서 put_object 로 넘기면 파일이 통째로 메모리에 올라갑니다.
        """
        bucket, key = parse_s3_uri(output_uri)
        client = self._ensure_client()

        def _put() -> None:
            with local_path.open("rb") as fh:
                client.upload_fileobj(fh, bucket, key)

        await asyncio.to_thread(_put)

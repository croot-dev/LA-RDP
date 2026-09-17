"""오브젝트 스토리지 — `s3://bucket/key` 를 읽고 쓰는 얇은 껍질.

boto3 를 여기 한 곳에서만 부른다. 조립(`assemble.py`)은 이 세 메서드만 알고,
테스트는 dict 로 된 가짜를 꽂는다.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class Obj:
    """프리픽스 밑의 오브젝트 하나 — 이름과 크기만. 내용은 `get` 으로."""

    uri: str
    name: str
    size: int


class Storage(Protocol):
    def list(self, prefix: str) -> list[Obj]: ...
    def get(self, uri: str) -> bytes: ...
    def put(self, uri: str, data: bytes) -> None: ...


def split(uri: str) -> tuple[str, str]:
    if not uri.startswith("s3://"):
        raise ValueError(f"s3 URI 가 아니다: {uri!r}")
    bucket, _, key = uri[len("s3://") :].partition("/")
    return bucket, key


class S3Storage:
    def __init__(self, *, endpoint: str, access_key: str, secret_key: str, region: str) -> None:
        import boto3
        from botocore.config import Config

        self._client: Any = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=Config(s3={"addressing_style": "path"}),
        )

    def list(self, prefix: str) -> list[Obj]:
        bucket, key = split(prefix)
        out: list[Obj] = []
        token: str | None = None
        while True:
            kwargs = {"Bucket": bucket, "Prefix": key}
            if token:
                kwargs["ContinuationToken"] = token
            page = self._client.list_objects_v2(**kwargs)
            for item in page.get("Contents", []):
                name = item["Key"][len(key) :]
                if name:
                    out.append(
                        Obj(uri=f"s3://{bucket}/{item['Key']}", name=name, size=int(item["Size"]))
                    )
            if not page.get("IsTruncated"):
                return out
            token = page.get("NextContinuationToken")

    def get(self, uri: str) -> bytes:
        bucket, key = split(uri)
        return self._client.get_object(Bucket=bucket, Key=key)["Body"].read()

    def put(self, uri: str, data: bytes) -> None:
        bucket, key = split(uri)
        self._client.put_object(Bucket=bucket, Key=key, Body=data)


__all__ = ["Obj", "S3Storage", "Storage", "split"]

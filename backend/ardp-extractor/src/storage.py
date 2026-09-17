"""입출력 — `s3://버킷/키` 는 S3 게이트웨이에 직접, 절대경로는 샘플 전용 시험 손잡이.

**`input_uri` 에 적힌 것만 읽고 `output_uri` 밑에만 쓴다** (component-surface.md §6).
"""

from __future__ import annotations

from pathlib import Path

from .settings import ExtractorSettings


class Storage:
    def __init__(self, settings: ExtractorSettings) -> None:
        self._settings = settings
        self._client = None

    def accepts(self, uri: str) -> bool:
        if uri.startswith("s3://"):
            return True
        return self._settings.extractor_allow_local_paths and uri.startswith("/")

    def read(self, uri: str) -> bytes:
        if uri.startswith("s3://"):
            bucket, key = _split(uri)
            return self._s3().get_object(Bucket=bucket, Key=key)["Body"].read()
        return self._local(uri).read_bytes()

    def write(self, prefix: str, name: str, data: bytes) -> str:
        """`prefix` 밑에 `name` 으로 쓰고 절대 주소를 돌려준다. 같은 자리에 두 번 써도 안전하다."""
        if prefix.startswith("s3://"):
            bucket, key = _split(prefix)
            self._s3().put_object(Bucket=bucket, Key=key + name, Body=data)
            return prefix + name
        target = self._local(prefix) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return str(target)

    def _local(self, uri: str) -> Path:
        if not self.accepts(uri) or uri.startswith("s3://"):
            raise ValueError(f"로컬 경로를 받지 않는다 (ARDP_EXTRACTOR_ALLOW_LOCAL_PATHS): {uri!r}")
        return Path(uri)

    def _s3(self):
        if self._client is None:
            import boto3

            s = self._settings
            if not s.s3_endpoint:
                raise RuntimeError("ARDP_S3_ENDPOINT 가 비었다")
            self._client = boto3.client(
                "s3",
                endpoint_url=s.s3_endpoint,
                aws_access_key_id=s.s3_access_key,
                aws_secret_access_key=s.s3_secret_key,
                region_name=s.s3_region,
            )
        return self._client


def _split(uri: str) -> tuple[str, str]:
    bucket, _, key = uri[len("s3://") :].partition("/")
    return bucket, key


__all__ = ["Storage"]

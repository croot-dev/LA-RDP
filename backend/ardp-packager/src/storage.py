"""오브젝트 스토리지. `s3://bucket/key` 를 읽고 쓰고 멀티파트로 업로드한다.

boto3 는 이 파일에서만 부른다. 봉인 로직은 `Storage` 프로토콜만 알고,
테스트와 `demo` 는 `MemoryStorage` 를 쓴다.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any, BinaryIO, Protocol


@dataclass(frozen=True)
class Obj:
    """프리픽스 밑의 오브젝트 하나. 이름은 프리픽스 기준 상대경로다."""

    uri: str
    name: str
    size: int


class Storage(Protocol):
    def list(self, prefix: str) -> list[Obj]: ...
    def open(self, uri: str) -> BinaryIO: ...
    def size(self, uri: str) -> int: ...
    def put(self, uri: str, data: bytes) -> None: ...
    def upload(self, uri: str, fp: BinaryIO) -> None: ...
    def start_multipart(self, uri: str) -> str: ...
    def upload_part(self, uri: str, upload_id: str, number: int, data: bytes) -> str: ...
    def complete_multipart(self, uri: str, upload_id: str, etags: list[str]) -> None: ...
    def abort_multipart(self, uri: str, upload_id: str) -> None: ...
    def abort_stale(self, uri: str) -> None: ...
    def delete(self, uri: str) -> None: ...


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
                # 폴더 표시용 빈 키(`…/`)는 파일이 아니므로 제외한다.
                if name and not name.endswith("/"):
                    out.append(
                        Obj(uri=f"s3://{bucket}/{item['Key']}", name=name, size=int(item["Size"]))
                    )
            if not page.get("IsTruncated"):
                return out
            token = page.get("NextContinuationToken")

    def open(self, uri: str) -> BinaryIO:
        bucket, key = split(uri)
        return self._client.get_object(Bucket=bucket, Key=key)["Body"]

    def size(self, uri: str) -> int:
        bucket, key = split(uri)
        return int(self._client.head_object(Bucket=bucket, Key=key)["ContentLength"])

    def put(self, uri: str, data: bytes) -> None:
        bucket, key = split(uri)
        self._client.put_object(Bucket=bucket, Key=key, Body=data)

    def upload(self, uri: str, fp: BinaryIO) -> None:
        bucket, key = split(uri)
        self._client.upload_fileobj(fp, bucket, key)

    def start_multipart(self, uri: str) -> str:
        bucket, key = split(uri)
        return self._client.create_multipart_upload(Bucket=bucket, Key=key)["UploadId"]

    def upload_part(self, uri: str, upload_id: str, number: int, data: bytes) -> str:
        bucket, key = split(uri)
        response = self._client.upload_part(
            Bucket=bucket, Key=key, UploadId=upload_id, PartNumber=number, Body=data
        )
        return response["ETag"]

    def complete_multipart(self, uri: str, upload_id: str, etags: list[str]) -> None:
        bucket, key = split(uri)
        parts = [{"PartNumber": n, "ETag": etag} for n, etag in enumerate(etags, start=1)]
        self._client.complete_multipart_upload(
            Bucket=bucket, Key=key, UploadId=upload_id, MultipartUpload={"Parts": parts}
        )

    def abort_multipart(self, uri: str, upload_id: str) -> None:
        bucket, key = split(uri)
        self._client.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id)

    def abort_stale(self, uri: str) -> None:
        """이 키로 열려 있는 멀티파트 업로드를 모두 취소한다.

        재시작 전 봉인이 남긴 조각을 지우기 위해서다.
        """
        bucket, key = split(uri)
        page = self._client.list_multipart_uploads(Bucket=bucket, Prefix=key)
        for upload in page.get("Uploads", []):
            if upload["Key"] == key:
                self.abort_multipart(uri, upload["UploadId"])

    def delete(self, uri: str) -> None:
        bucket, key = split(uri)
        self._client.delete_object(Bucket=bucket, Key=key)


class MemoryStorage:
    """메모리 안의 저장소. 테스트와 `demo` 가 S3 없이 봉인을 실행할 때 쓴다."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.aborted: list[str] = []
        self._uploads: dict[str, tuple[str, dict[int, bytes]]] = {}

    @property
    def open_uploads(self) -> int:
        return len(self._uploads)

    def list(self, prefix: str) -> list[Obj]:
        return [
            Obj(uri=uri, name=uri[len(prefix) :], size=len(data))
            for uri, data in sorted(self.objects.items())
            if uri.startswith(prefix) and uri != prefix
        ]

    def open(self, uri: str) -> BinaryIO:
        return io.BytesIO(self.objects[uri])

    def size(self, uri: str) -> int:
        return len(self.objects[uri])

    def put(self, uri: str, data: bytes) -> None:
        self.objects[uri] = bytes(data)

    def upload(self, uri: str, fp: BinaryIO) -> None:
        self.objects[uri] = fp.read()

    def start_multipart(self, uri: str) -> str:
        upload_id = f"upload-{len(self._uploads) + len(self.aborted) + 1}"
        self._uploads[upload_id] = (uri, {})
        return upload_id

    def upload_part(self, uri: str, upload_id: str, number: int, data: bytes) -> str:
        self._uploads[upload_id][1][number] = bytes(data)
        return f"etag-{number}"

    def complete_multipart(self, uri: str, upload_id: str, etags: list[str]) -> None:
        _, parts = self._uploads.pop(upload_id)
        self.objects[uri] = b"".join(parts[n] for n in range(1, len(etags) + 1))

    def abort_multipart(self, uri: str, upload_id: str) -> None:
        self._uploads.pop(upload_id, None)
        self.aborted.append(uri)

    def abort_stale(self, uri: str) -> None:
        for upload_id, (key, _) in list(self._uploads.items()):
            if key == uri:
                self.abort_multipart(uri, upload_id)

    def delete(self, uri: str) -> None:
        self.objects.pop(uri, None)


__all__ = ["MemoryStorage", "Obj", "S3Storage", "Storage", "split"]

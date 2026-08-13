"""`ObjectStorePort` 의 S3 구현 — 개발은 SeaweedFS, 운영은 고객 인스턴스.

── 왜 `ardp-core` 가 아니라 여기 있는가 ─────────────────────────────
`boto3` 는 인프라다. core 가 그것을 import 하면 규칙 1이 깨진다
(`test_01_boundary` 가 막는다). core 는 `ObjectStorePort` 라는 **계약**만 갖고,
그 계약을 실제 바이트로 옮기는 일은 어댑터의 몫이다.

DataConnector 의 목적지가 오브젝트 스토리지이므로 어댑터가 이 모듈에 산다.
파이프라인의 다른 단계가 같은 구현을 필요로 하는 시점에 공용 모듈로 올린다 —
그때가 되면 «두 곳이 쓴다»는 근거가 생긴다. 지금 올리면 근거 없이 모듈만 는다.

── path-style 주소를 강제하는 이유 ──────────────────────────────────
boto3 는 기본이 virtual-host 스타일(`http://<bucket>.<host>/`)이다. SeaweedFS 도,
사내 MinIO 도 그 이름을 DNS 로 풀지 못한다. 기본값 그대로 두면 «연결은 되는데
버킷을 못 찾는» 형태로 실패하고, 그 메시지는 자격증명 문제처럼 보인다.
"""

from __future__ import annotations

from typing import BinaryIO

import boto3
from ardp.connector.settings import S3Settings
from botocore.client import Config
from botocore.exceptions import ClientError

SCHEME = "s3://"


class ObjectStoreError(RuntimeError):
    """저장소가 응답했지만 우리가 기대한 것이 아니다. 조용히 넘기지 않는다."""


class S3ObjectStore:
    """`ObjectStorePort`. 기본 버킷 하나에 키로만 접근한다.

    엔진의 산출물과 오케스트레이터의 핸드오프 봉투가 «같은 문»을 쓴다.
    저장소 추상화가 두 벌이 되면 엔진을 바꿀 때 한쪽이 발목을 잡는다.
    """

    name = "s3"

    def __init__(self, settings: S3Settings | None = None) -> None:
        self._settings = settings or S3Settings()
        self._bucket = self._settings.s3_bucket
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

    # ── 준비 ───────────────────────────────────────────────────────
    def ensure_bucket(self) -> None:
        """버킷이 없으면 만든다. **부팅 때 한 번 부르는 것을 전제로 한다.**

        쓰기마다 확인하면 요청이 두 배가 되고, 첫 쓰기에서 «없는 버킷» 오류로
        죽는 것은 「설정이 틀렸나 / 스토리지가 죽었나」를 구분하지 못하게 한다.
        """
        try:
            self._client.head_bucket(Bucket=self._bucket)
            return
        except ClientError as exc:
            if _status_of(exc) not in (403, 404):
                raise
        try:
            self._client.create_bucket(Bucket=self._bucket)
        except ClientError as exc:
            # 동시에 두 프로세스가 부팅하면 한쪽이 진다. 진 쪽도 목적은 달성했다.
            if _code_of(exc) not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
                raise

    # ── 키 · URI ───────────────────────────────────────────────────
    def uri_for(self, key: str) -> str:
        return f"{SCHEME}{self._bucket}/{key}"

    def key_for(self, uri: str) -> str:
        """`s3://<bucket>/<key>` → `<key>`.

        다른 버킷을 가리키는 URI 는 «조용히» 우리 버킷에서 찾지 않는다.
        그렇게 하면 다른 실행의 산출물을 읽고도 성공한 것처럼 보인다.
        """
        if not uri.startswith(SCHEME):
            return uri.lstrip("/")
        bucket, _, key = uri[len(SCHEME) :].partition("/")
        if bucket != self._bucket:
            raise ObjectStoreError(
                f"{uri}: 이 저장소의 버킷은 {self._bucket!r} 이다 — 다른 버킷의 참조다"
            )
        return key

    # ── 바이트 ─────────────────────────────────────────────────────
    def put_bytes(self, key: str, data: bytes) -> str:
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data)
        return self.uri_for(key)

    def put_stream(self, key: str, stream: BinaryIO) -> str:
        """`ObjectWriterPort`. **바이트를 메모리에 모으지 않는다.**

        `upload_fileobj` 는 큰 파일을 알아서 멀티파트로 나눠 올린다. 우리가 읽어서
        `put_object` 로 넘기면 파일 하나가 통째로 메모리에 올라가고, 512MB 짜리
        압축 파일에서만 죽는 형태가 된다.
        """
        self._client.upload_fileobj(stream, self._bucket, key)
        return self.uri_for(key)

    def get_bytes(self, key: str) -> bytes:
        try:
            return self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
        except ClientError as exc:
            if _status_of(exc) == 404 or _code_of(exc) in ("NoSuchKey", "404"):
                raise FileNotFoundError(f"{self.uri_for(key)}: 없는 키다") from exc
            raise

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except ClientError as exc:
            if _status_of(exc) in (403, 404):
                return False
            raise

    # ── 버킷을 명시하는 형태 ───────────────────────────────────────
    def put(self, bucket: str, key: str, data: bytes) -> str:
        self._client.put_object(Bucket=bucket, Key=key, Body=data)
        return f"{SCHEME}{bucket}/{key}"

    def get(self, uri: str) -> bytes:
        if uri.startswith(SCHEME):
            bucket, _, key = uri[len(SCHEME) :].partition("/")
        else:
            bucket, key = self._bucket, uri.lstrip("/")
        return self._client.get_object(Bucket=bucket, Key=key)["Body"].read()


def _status_of(exc: ClientError) -> int:
    return int(exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0))


def _code_of(exc: ClientError) -> str:
    return str(exc.response.get("Error", {}).get("Code", ""))


__all__ = ["ObjectStoreError", "S3ObjectStore"]

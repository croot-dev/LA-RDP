"""object.s3 — ObjectStorePort 의 한 구현. **S3 API 를 말하는 것이면 무엇이든.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

── 이름이 `s3` 인데 AWS 전용이 아닌 이유 ────────────────────────────
포트가 요구하는 것은 키-값 저장이고, 이 구현이 요구하는 것은 **S3 API** 다.
그래서 `endpoint_url` 하나로 대상이 바뀐다.

    SeaweedFS   http://localhost:8333      개발·개발서버 (infra/compose)
    AWS S3      (endpoint_url 없음)         고객이 AWS 를 쓸 때
    그 밖        어떤 S3 호환 게이트웨이든

바인딩 이름을 `seaweedfs` 로 두지 «않은» 것은 의도다. 그렇게 두면 고객사가
AWS 를 쓸 때 새 구현을 만들어야 하고, 두 구현이 같은 코드를 두 벌 갖게 된다.
제품 이름이 아니라 **계약 이름**으로 두는 편이 옳다.

── URI 를 `s3://버킷/키` 로 두는 이유 ───────────────────────────────
`ArtifactRef.uri` 는 계보에 «영구히» 남는다. 거기에 `http://localhost:8333/...` 처럼
엔드포인트가 박히면, 스토리지를 옮기는 순간 과거 실행의 참조가 전부 끊긴다.
`s3://` 스킴은 «어디에 있는지»만 말하고 «어떻게 닿는지»는 설정에 남긴다.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from ardp.autoconfigure import conditional_on_property

SCHEME = "s3"


class S3ObjectStore:
    name = "s3"

    def __init__(self, client: Any, bucket: str) -> None:
        self._client = client
        self._bucket = bucket
        self._ensure_bucket()

    # ── 키 ↔ URI ─────────────────────────────────────────────────────
    def uri_for(self, key: str) -> str:
        return f"{SCHEME}://{self._bucket}/{key}"

    def key_for(self, uri: str) -> str:
        parsed = urlparse(uri)
        if parsed.scheme != SCHEME:
            raise ValueError(f"{self.name}: 다룰 수 없는 URI 스킴 — {uri}")
        if parsed.netloc != self._bucket:
            raise ValueError(
                f"{self.name}: 다른 버킷의 참조다 — {parsed.netloc} (설정된 버킷: {self._bucket}). "
                "과거 실행의 산출물을 다른 버킷에서 찾으려 하고 있다"
            )
        return parsed.path.lstrip("/")

    # ── 기본 버킷 ────────────────────────────────────────────────────
    def put_bytes(self, key: str, data: bytes) -> str:
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data)
        return self.uri_for(key)

    def get_bytes(self, key: str) -> bytes:
        try:
            return self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
        except self._client.exceptions.NoSuchKey as exc:
            raise FileNotFoundError(f"{self.name}: 없는 키 — {key}") from exc

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise
        return True

    # ── 임의 버킷 ────────────────────────────────────────────────────
    def put(self, bucket: str, key: str, data: bytes) -> str:
        self._client.put_object(Bucket=bucket, Key=key, Body=data)
        return f"{SCHEME}://{bucket}/{key}"

    def get(self, uri: str) -> bytes:
        parsed = urlparse(uri)
        body = self._client.get_object(Bucket=parsed.netloc, Key=parsed.path.lstrip("/"))
        return body["Body"].read()

    def _ensure_bucket(self) -> None:
        """버킷이 없으면 만든다.

        개발에서 «버킷을 먼저 만드세요»가 첫 실행의 마찰이 된다. 운영에서는
        이미 있으므로 이 호출이 아무 일도 하지 않는다 — 있으면 조용히 넘어간다.
        """
        from botocore.exceptions import ClientError

        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError:
            try:
                self._client.create_bucket(Bucket=self._bucket)
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "")
                if code not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
                    raise


@conditional_on_property("stores.object.binding", having_value="s3")
def autoconfigure(props: dict[str, Any]) -> S3ObjectStore:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다.

    자격증명은 여기서 «읽지 않는다». boto3 의 표준 체인(환경변수 · 인스턴스 프로파일 ·
    IRSA)이 그것을 담당한다. 설정 파일에 비밀을 적게 만드는 순간 그 파일이
    리포에 커밋된다.
    """
    import boto3
    from botocore.config import Config

    client = boto3.client(
        "s3",
        endpoint_url=props.get("endpoint_url"),
        region_name=str(props.get("region", "us-east-1")),
        config=Config(
            signature_version="s3v4",
            # SeaweedFS·MinIO 같은 게이트웨이는 «가상 호스트» 스타일 주소를 못 만든다.
            # localhost 앞에 버킷 이름을 붙일 수 없기 때문이다.
            s3={"addressing_style": str(props.get("addressing_style", "path"))},
            retries={"max_attempts": int(props.get("max_attempts", 3)), "mode": "standard"},
        ),
    )
    return S3ObjectStore(client=client, bucket=str(props.get("bucket", "ardp")))

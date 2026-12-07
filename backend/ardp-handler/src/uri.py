"""URI 규칙. 위치는 항상 완전한 URI 로 저장.

    s3://ardp/job/{job_id}/{component_id}/{run_id}/

- 저장된 URI 를 읽을 때 버킷 · 호스트를 현재 설정으로 다시 조립하지 않음. 설정이 바뀌면
  과거 행이 어느 버킷이었는지 잃기 때문. 계보는 실제로 쓴 위치의 기록
- authority 의 뜻은 컬럼마다 상이. `source_uri` · `delivered_uri` 는 커넥션 이름,
  run 의 `output_uri` 는 버킷
- 계보와 컴포넌트에 같은 `s3://` URI 사용. 컴포넌트는 자기 자격증명으로 S3 게이트웨이에 직접 접근
"""

from __future__ import annotations

from dataclasses import dataclass

#: 커넥션 종류. `connection_uri()` 의 scheme. 원천 · 목적지 방향과 무관.
CONNECTION_TYPES = frozenset({"ftp", "sftp", "nas", "s3", "db", "file"})


class MalformedUri(ValueError):
    """규칙을 벗어난 URI. 무시하면 위치 정보를 잃으므로 예외로 중단."""


@dataclass(frozen=True, slots=True)
class Uri:
    """`scheme://authority/path` 로 나눈 URI."""

    scheme: str
    authority: str
    path: str

    def __str__(self) -> str:
        return f"{self.scheme}://{self.authority}{self.path}"

    @property
    def key(self) -> str:
        """S3 오브젝트 키. 앞 `/` 를 뗀 path."""
        return self.path.lstrip("/")

    @property
    def bucket(self) -> str:
        """스토리지 URI 의 버킷(authority)."""
        return self.authority

    @property
    def connection(self) -> str:
        """커넥션 URI 의 커넥션 이름(authority).

        기록용. 이름이 바뀌어도 과거 행은 당시 이름을 유지하는 것이 정상.
        조인 · 조회에는 사용 불가. `connection_id` 를 사용.
        """
        return self.authority


def parse(value: str) -> Uri:
    """`scheme://authority/path` 분해. path 는 원문 그대로 유지.

    `urlsplit` 미사용. 웹 URL 규칙으로 `#` 뒤를 fragment, `?` 뒤를 query 로 잘라 내지만
    S3 키에서는 둘 다 일반 문자(`# 가이드.md`)이기 때문. 퍼센트 인코딩도 풀지 않음.
    인코딩은 HTTP 구간(query · Presigned URL)의 책임.

    Raises:
        MalformedUri: 스킴이나 authority 가 없을 때.
    """
    scheme, separator, rest = value.partition("://")
    if not separator or not scheme:
        raise MalformedUri(f"스킴이 없다 — 위치는 완전한 URI 여야 한다: {value!r}")
    authority, slash, path = rest.partition("/")
    if not authority:
        raise MalformedUri(f"authority 가 없다 — 버킷/커넥션이 빠졌다: {value!r}")
    return Uri(scheme=scheme.lower(), authority=authority, path=slash + path)


def build(scheme: str, authority: str, path: str) -> str:
    """`scheme://authority/path` 조립. path 앞 `/` 는 하나로 정규화.

    Raises:
        MalformedUri: authority 가 비었을 때.
    """
    if not authority:
        raise MalformedUri(f"authority 가 비었다 — {scheme}:// 뒤에 올 것이 없다")
    return str(Uri(scheme=scheme, authority=authority, path="/" + path.lstrip("/")))


# ── connection ───────────────────────────────────────────────────────


def connection_uri(connection_type: str, connection: str, path: str) -> str:
    """커넥션 URI(`ftp://ftp-dev/data/a.pdf`). scheme 이 path 의 해석 방법을 결정.

    path 의 뜻은 종류마다 상이. ftp · sftp · nas 는 경로, s3 는 오브젝트 키,
    db 는 `스키마.테이블`.

    원천과 목적지가 같은 함수 사용. 규칙이 둘이면 같은 서버를 양방향으로 쓸 때
    URI 가 두 벌이 되기 때문.

    Raises:
        MalformedUri: 모르는 커넥션 종류이거나 authority 가 비었을 때.
    """
    if connection_type not in CONNECTION_TYPES:
        raise MalformedUri(
            f"모르는 connection 종류: {connection_type!r} — {sorted(CONNECTION_TYPES)}"
        )
    return build(connection_type, connection, path)


def connection_path(value: str) -> str:
    """드라이버에 넘길 path. FTP `RETR` 등에는 URI 전체가 아니라 path 만 전달 필요."""
    return parse(value).path


def filename_of(source_uri: str) -> str:
    """원본 파일명. `source_uri` 의 마지막 path segment.

    Raises:
        MalformedUri: path 가 `/` 로 끝나 파일명이 없을 때.
    """
    path = parse(source_uri).path
    name = path.rsplit("/", 1)[-1]
    if not name:
        raise MalformedUri(f"파일명을 못 뽑았다 — 경로가 슬래시로 끝난다: {source_uri!r}")
    return name


# ── 스토리지 ─────────────────────────────────────────────────────────
# 경로는 관리 ID 셋(`job_id` · `component_id` · `run_id`)으로만 구성.
#
#     s3://ardp/job/{job_id}/{component_id}/{run_id}/
#
# 모듈 이름 · 파일 ID 는 경로에 미포함. 모듈은 이미 `run_id` 재료(`module_id`)라
# 경로에 또 쓰면 같은 정보가 두 곳에 생기기 때문(identity.py).
#
# 같은 자리에 다시 써도 안전한 근거는 `run_id` 가 결정론적이라는 점 하나. 난수였다면
# 재전송마다 새 폴더가 생겨 고아 산출물이 쌓임. 내용 해시는 계산하지 않음.


def run_prefix(bucket: str, job_id: int, component_id: int, run_id: str) -> str:
    """run 프리픽스 `s3://{bucket}/job/{job_id}/{component_id}/{run_id}/`.

    `/` 로 끝남. 컴포넌트에 넘기는 `output_uri` 가 파일이 아니라 프리픽스인 이유는
    산출물이 여러 개일 수 있기 때문(extractor 는 `document.json` · `chunks.jsonl` · `assets/*`).
    """
    return build("s3", bucket, f"job/{job_id}/{component_id}/{run_id}/")


def job_prefix(bucket: str, job_id: int) -> str:
    """Job 프리픽스 `s3://{bucket}/job/{job_id}/`.

    Job 이 지금까지 쌓은 산출물 전체를 가리킴. 어느 파일을 읽을지는 받는 컴포넌트가 결정.
    """
    return build("s3", bucket, f"job/{job_id}/")


def component_prefix(bucket: str, job_id: int, component_id: int) -> str:
    """컴포넌트 프리픽스 `s3://{bucket}/job/{job_id}/{component_id}/`.

    문서별 산출물을 모아 읽는 `n-file` 단계의 `input_uri`. 프리픽스 안에 실패 · 재시도한
    run 의 흔적도 있으므로 읽을 대상의 정본은 `parameters.documents`.
    """
    return build("s3", bucket, f"job/{job_id}/{component_id}/")


def bundle_uri(bucket: str, job_id: int) -> str:
    """Job 단위 번들 `s3://{bucket}/job/{job_id}/bundle.tar.gz`.

    `job_id` 기반이라 결정론적. 재시도해도 같은 자리에 덮어씀.

    `ardp-packager/publishing` 의 실제 입력은 봉인 단계가 콜백으로 준 `output_uri`.
    이 값은 그것이 없을 때의 대체값.
    """
    return build("s3", bucket, f"job/{job_id}/bundle.tar.gz")


# ── 컴포넌트에 넘기는 주소 ───────────────────────────────────────────
# 계보와 컴포넌트에 같은 `s3://` URI 전달. 컴포넌트가 다른 서버에 있을 수 있어
# (2026-09-03 결정) 자격증명 없는 filer HTTP 읽기를 전제할 수 없기 때문. 각 컴포넌트는
# `ARDP_S3_*` 자격증명으로 S3 게이트웨이에 직접 읽고 씀.


def under(prefix: str, uri: str) -> bool:
    """`uri` 가 `prefix` 아래인지 여부. `prefix` 끝에 `/` 가 없으면 붙여서 비교."""
    return uri.startswith(prefix if prefix.endswith("/") else prefix + "/")


__all__ = [
    "CONNECTION_TYPES",
    "MalformedUri",
    "Uri",
    "build",
    "bundle_uri",
    "connection_path",
    "connection_uri",
    "filename_of",
    "job_prefix",
    "parse",
    "run_prefix",
    "under",
]

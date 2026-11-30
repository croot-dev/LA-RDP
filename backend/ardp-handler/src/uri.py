"""URI 규칙 — 위치는 언제나 **완전한 URI** 로 저장

    s3://ardp/job/{job_id}/{component_id}/{run_id}/

- 버킷·호스트를 설정에서 «조립»하지 않음. 조립하면 과거 행이 어느 버킷인지 알 수 없음
- 계보는 「지금 설정으로 계산하면 어디일 것」이 아니라 **「실제로 여기에 썼다」**
- authority 의 뜻은 컬럼마다 다름 — `source_uri`·`delivered_uri` 는 커넥션 이름,
  run 의 `output_uri` 는 버킷
- 계보에도 컨테이너에도 `s3://` 다. 컴포넌트가 자격증명으로 S3 게이트웨이에 직접 접근한다
"""

from __future__ import annotations

from dataclasses import dataclass

#: connection 이 다룰 수 있는 종류. `source_uri` 의 scheme 이 된다.
#: **방향과 무관하다** — 같은 드라이버가 읽고 쓴다.
CONNECTION_TYPES = frozenset({"ftp", "sftp", "nas", "s3", "db", "file"})


class MalformedUri(ValueError):
    """URI 가 규칙을 벗어났다. 조용히 넘기지 않는다 — 위치를 잃는 것과 같다."""


@dataclass(frozen=True, slots=True)
class Uri:
    scheme: str
    authority: str
    path: str

    def __str__(self) -> str:
        return f"{self.scheme}://{self.authority}{self.path}"

    @property
    def key(self) -> str:
        """오브젝트 키 — 앞 슬래시를 뗀 path. S3 계열에서 쓴다."""
        return self.path.lstrip("/")

    @property
    def bucket(self) -> str:
        """스토리지 URI 에서 authority 는 버킷이다."""
        return self.authority

    @property
    def connection(self) -> str:
        """connection URI 에서 authority 는 커넥션 «이름»이다.

        기록용이다. 이름이 바뀌면 과거 행은 옛 이름을 그대로 담고 있고
        그게 그때의 사실이므로 옳다. **조인과 조회는 언제나 `connection_id` 로 한다.**
        """
        return self.authority


def parse(value: str) -> Uri:
    """`scheme://authority/path` 를 나눈다. path 는 글자 그대로다.

    `urlsplit` 을 쓰지 않는다 — 웹 URL 규칙으로 `#` 뒤를 fragment, `?` 뒤를 query 로
    잘라 내기 때문이다. S3 키에서 둘은 그냥 글자다(`# 가이드.md`). 퍼센트 인코딩도
    풀지 않는다 — 인코딩은 HTTP 를 지나는 구간(query · Presigned URL)의 일이다.
    """
    scheme, separator, rest = value.partition("://")
    if not separator or not scheme:
        raise MalformedUri(f"스킴이 없다 — 위치는 완전한 URI 여야 한다: {value!r}")
    authority, slash, path = rest.partition("/")
    if not authority:
        raise MalformedUri(f"authority 가 없다 — 버킷/커넥션이 빠졌다: {value!r}")
    return Uri(scheme=scheme.lower(), authority=authority, path=slash + path)


def build(scheme: str, authority: str, path: str) -> str:
    if not authority:
        raise MalformedUri(f"authority 가 비었다 — {scheme}:// 뒤에 올 것이 없다")
    return str(Uri(scheme=scheme, authority=authority, path="/" + path.lstrip("/")))


# ── connection ───────────────────────────────────────────────────────


def connection_uri(connection_type: str, connection: str, path: str) -> str:
    """`ftp://ftp-dev/data/a.pdf` — scheme 이 path 의 «해석 방법»을 정한다.

    종류마다 path 의 뜻이 다르다. ftp·sftp·nas 는 경로, s3 는 오브젝트 키,
    db 는 `스키마.테이블` 이다. 형태가 달라도 스킴을 보면 어떻게 읽을지 안다.

    **inbound 와 outbound 가 같은 함수를 쓴다**. 받는 자리와 보내는
    자리를 다른 규칙으로 적으면 같은 서버를 양방향으로 쓸 때 두 벌이 된다.
    """
    if connection_type not in CONNECTION_TYPES:
        raise MalformedUri(
            f"모르는 connection 종류: {connection_type!r} — {sorted(CONNECTION_TYPES)}"
        )
    return build(connection_type, connection, path)


def connection_path(value: str) -> str:
    """드라이버에 넘길 값. FTP `RETR` 에 URI 전체를 넘기면 안 된다."""
    return parse(value).path


def filename_of(source_uri: str) -> str:
    """원본 파일명 — `source_uri` 의 마지막 path segment."""
    path = parse(source_uri).path
    name = path.rsplit("/", 1)[-1]
    if not name:
        raise MalformedUri(f"파일명을 못 뽑았다 — 경로가 슬래시로 끝난다: {source_uri!r}")
    return name


# ── 스토리지 ─────────────────────────────────────────────────────────
# **경로가 곧 관리 ID 셋이다**.
#
#     s3://ardp/job/{job_id}/{component_id}/{run_id}/
#
# `{run}` 도 `{file_id}` 도 쓰지 않는다 — **축이 아닌 것을 신원 자리에 두지
# 않는다.** `run`(모듈 이름)은 이미 `run_id` 안에 재료로 들어가 있어(identity.py),
# 경로에 또 쓰면 같은 정보가 두 자리에 있게 된다.
#
# **「같은 자리에 두 번 써도 안전하다」를 지탱하는 것은 `run_id` 가 «결정론적»이라는
# 사실 하나뿐이다.** 난수였다면 타임아웃 스윕이 되돌려 다시 보낼 때마다 고아
# 산출물이 쌓인다. 내용 해시는 계산하지 않는다 (interface.md §2.2).


def run_prefix(bucket: str, job_id: int, component_id: int, run_id: str) -> str:
    """`s3://ardp/job/{job_id}/{component_id}/{run_id}/` — **프리픽스**.

    슬래시로 끝난다. 컨테이너에 넘기는 `output_uri` 가 이 모양인 이유는 산출물이
    여러 장일 수 있기 때문이다 — extractor 하나가 `document.json` · `chunks.jsonl` ·
    `assets/*` 를 낸다.
    """
    return build("s3", bucket, f"job/{job_id}/{component_id}/{run_id}/")


def job_prefix(bucket: str, job_id: int) -> str:
    """`s3://ardp/job/{job_id}/` — Job 전체가 사는 자리.

    `n-file` 단계의 `input_uri`. 개별 파일이 아니라 **Job 이 지금까지 쌓은 것 전부**를
    가리킴 — 어느 파일을 읽을지는 그 컴포넌트가 정함 (`OR-204`).
    """
    return build("s3", bucket, f"job/{job_id}/")


def component_prefix(bucket: str, job_id: int, component_id: int) -> str:
    """`s3://ardp/job/{job_id}/{component_id}/` — 그 Job 에서 한 컴포넌트가 쓴 것 전부.

    문서별 산출물을 모아 읽는 `n-file` 단계의 `input_uri`. 프리픽스 안에는 실패하거나
    재시도된 run 의 흔적도 있으므로 읽을 대상의 정본은 `parameters.documents` 다.
    """
    return build("s3", bucket, f"job/{job_id}/{component_id}/")


def bundle_uri(bucket: str, job_id: int) -> str:
    """`s3://ardp/job/{job_id}/bundle.tar.gz` — Job 단위 번들.

    `job_id` 기반이라 결정론적이다. 배리어가 크래시 후 재시도해도 같은 자리에
    덮어쓴다 — run 단위 URI 가 `run_id` 기반인 것과 같은 이유다.

    이 자리에서 집어 목적지로 보내는 것은 `ardp-packager/publishing` 이다.
    실제 입력은 봉인 단계가 콜백으로 준 `output_uri` 이고, 이 값은 그것이 없을 때의 대비다.
    """
    return build("s3", bucket, f"job/{job_id}/bundle.tar.gz")


# ── 컨테이너가 보는 주소 ─────────────────────────────────────────────
# 계보에도 컨테이너에도 같은 `s3://` 를 준다. 컴포넌트는 다른 서버에 있을 수 있어
# (2026-09-03 결정) 자격증명 없는 filer HTTP 읽기를 전제할 수 없다. 각 컴포넌트가
# `ARDP_S3_*` 자격증명으로 S3 게이트웨이에 직접 읽고 쓴다.


def under(prefix: str, uri: str) -> bool:
    """`uri` 가 `prefix` 밑인가. 프리픽스는 슬래시로 끝난다고 본다."""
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

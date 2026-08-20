"""URI 규칙 — **위치는 언제나 완전한 URI 로 저장한다.**

    s3://ardp/job/1/raw/10/a.pdf
    └┬┘   └┬─┘└──────┬──────────┘
   scheme  authority  path

버킷이나 호스트를 설정에서 «조립»하지 않는다. 한 번이라도 버킷을 바꾸면 키만
저장한 과거 행이 어느 버킷에 있는지 알 수 없게 된다 — 설정은 현재 값 하나뿐이기
때문이다. 리니지는 「지금 설정으로 계산하면 어디일 것이다」가 아니라
**「실제로 여기에 썼다」**여야 한다.

── 왜 이것이 core 에 있는가 ────────────────────────────────────────
`output_uri` 를 **부르는 쪽이 정해서 넘긴다** (ADR 0012 §2). 그러면 부르는 쪽과
받는 쪽이 같은 규칙을 알아야 하고, 그것이 곧 계약이다. 인프라 라이브러리를
하나도 쓰지 않으므로 규칙 1 에 걸리지 않는다.

authority 자리의 «뜻»은 컬럼마다 다르고, 그것이 이 파일의 유일한 규칙이다.

  · `source_uri`        → 커넥션 이름
  · `raw/extract/…_uri` → 버킷
  · `delivered_uri`     → 목적지 connection 이름 (ADR 0014 — outbound 도 connection 이다)
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

#: connection 이 다룰 수 있는 종류. `source_uri` 의 scheme 이 된다.
#: **방향과 무관하다** — 같은 드라이버가 읽고 쓴다 (ADR 0014 §1).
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
    parts = urlsplit(value)
    if not parts.scheme:
        raise MalformedUri(f"스킴이 없다 — 위치는 완전한 URI 여야 한다: {value!r}")
    if not parts.netloc:
        raise MalformedUri(f"authority 가 없다 — 버킷/커넥션이 빠졌다: {value!r}")
    return Uri(scheme=parts.scheme, authority=parts.netloc, path=parts.path)


def build(scheme: str, authority: str, path: str) -> str:
    if not authority:
        raise MalformedUri(f"authority 가 비었다 — {scheme}:// 뒤에 올 것이 없다")
    return str(Uri(scheme=scheme, authority=authority, path="/" + path.lstrip("/")))


# ── connection ───────────────────────────────────────────────────────


def connection_uri(connection_type: str, connection: str, path: str) -> str:
    """`ftp://ftp-dev/data/a.pdf` — scheme 이 path 의 «해석 방법»을 정한다.

    종류마다 path 의 뜻이 다르다. ftp·sftp·nas 는 경로, s3 는 오브젝트 키,
    db 는 `스키마.테이블` 이다. 형태가 달라도 스킴을 보면 어떻게 읽을지 안다.

    **inbound 와 outbound 가 같은 함수를 쓴다** (ADR 0014). 받는 자리와 보내는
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
    """원본 파일명 — `source_uri` 의 마지막 path segment.

    `PipelineFile` 에 별도 `filename` 필드가 없어서 `source_uri` 에서 뽑는다.
    """
    path = parse(source_uri).path
    name = path.rsplit("/", 1)[-1]
    if not name:
        raise MalformedUri(f"파일명을 못 뽑았다 — 경로가 슬래시로 끝난다: {source_uri!r}")
    return name


# ── 스토리지 ─────────────────────────────────────────────────────────
# 버킷 하나(`ardp`) 아래 job_id → 단계 → file_id 로 폴더링한다.
#
# **`file_id` 로 폴더링하는 것이 재시도 안전성의 «전부»다** (ADR 0012 §5(a)).
# 내용 해시를 계산하지 않으므로, 「같은 파일이면 같은 자리」를 보장하는 것은
# 이 경로 규칙뿐이다. 재시도해도 같은 행이라 같은 키에 덮어쓴다.


def raw_uri(bucket: str, job_id: int, file_id: int, filename: str) -> str:
    """`s3://ardp/job/{job_id}/raw/{file_id}/{filename}`"""
    return build("s3", bucket, f"job/{job_id}/raw/{file_id}/{filename}")


def extract_uri(bucket: str, job_id: int, file_id: int, filename: str) -> str:
    """`s3://ardp/job/{job_id}/extract/{file_id}/{filename}`"""
    return build("s3", bucket, f"job/{job_id}/extract/{file_id}/{filename}")


def analyze_uri(bucket: str, job_id: int, file_id: int, filename: str) -> str:
    """`s3://ardp/job/{job_id}/analyze/{file_id}/{filename}`"""
    return build("s3", bucket, f"job/{job_id}/analyze/{file_id}/{filename}")


def bundle_uri(bucket: str, job_id: int) -> str:
    """`s3://ardp/job/{job_id}/bundle.tar.gz` — Job 단위 번들.

    `job_id` 기반이라 결정론적이다. 배리어가 크래시 후 재시도해도 같은 자리에
    덮어쓴다 — 파일 단위 URI 가 `file_id` 기반인 것과 같은 이유다.

    **여기까지가 `ardp-packager` 의 일이다.** 이 자리에서 집어 목적지로 보내는 것은
    `ardp-connector` 의 outbound connection 이 한다 (ADR 0014 §2).
    """
    return build("s3", bucket, f"job/{job_id}/bundle.tar.gz")


__all__ = [
    "CONNECTION_TYPES",
    "MalformedUri",
    "Uri",
    "analyze_uri",
    "build",
    "bundle_uri",
    "connection_path",
    "connection_uri",
    "extract_uri",
    "filename_of",
    "parse",
    "raw_uri",
]

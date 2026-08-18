"""URI 규칙.

**위치는 언제나 완전한 URI 로 저장한다.** 버킷이나 호스트를 설정에서 조립하지 않는다.

    s3://ardp/job/1/raw/10/a.pdf
    └┬┘   └┬─┘└──────┬──────────┘
   scheme  authority  path

버킷을 한 번이라도 바꾸면 키만 저장한 과거 행이 어느 버킷에 있는지 알 수 없게 된다 —
설정은 현재 값 하나뿐이기 때문이다. 리니지는 「지금 설정으로 계산하면 어디일 것이다」가
아니라 **「실제로 여기에 썼다」** 여야 한다.

authority 자리의 «뜻»은 컬럼마다 다르고, 그것이 이 파일의 유일한 규칙이다.

  · `source_uri`        → 커넥션 이름
  · `raw/extract/…_uri` → 버킷
  · `delivered_uri`     → 목적지 호스트 (배포처 접속정보를 어디 둘지에 달려 있다 —
                          아직 정해지지 않았다)
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

#: 소스에서 가져오는 종류. `source_uri` 의 scheme 이 된다.
SOURCE_TYPES = frozenset({"ftp", "sftp", "nas", "s3", "db", "file"})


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
        """소스 URI 에서 authority 는 커넥션 «이름»이다.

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


# ── 소스 ─────────────────────────────────────────────────────────────


def source_uri(source_type: str, connection: str, path: str) -> str:
    """`ftp://ftp-dev/data/a.pdf` — scheme 이 path 의 «해석 방법»을 정한다.

    종류마다 path 의 뜻이 다르다. ftp·sftp·nas 는 경로, s3 는 오브젝트 키,
    db 는 `스키마.테이블` 이다. 형태가 달라도 스킴을 보면 어떻게 읽을지 안다.
    """
    if source_type not in SOURCE_TYPES:
        raise MalformedUri(f"모르는 소스 종류: {source_type!r} — {sorted(SOURCE_TYPES)}")
    return build(source_type, connection, path)


def source_path(value: str) -> str:
    """드라이버에 넘길 값. FTP `RETR` 에 URI 전체를 넘기면 안 된다."""
    return parse(value).path


# ── 스토리지 ─────────────────────────────────────────────────────────
# 버킷 하나(`ardp`) 아래 job_id → {stage} → file_id 로 폴더링한다. `file_id`
# 는 pipeline_file 의 PK라 이미 job_id에 종속돼 있고, 재시도해도 같은 행이라
# 같은 키에 덮어쓴다 — 재시도 안전성을 이걸로 유지한다. sha256 은 계산·저장
# 하지 않는다(포기한 것: 내용이 같은 파일의 스토리지 레벨 재업로드 스킵 —
# `pipeline_file_identity` 제약 때문에 실제로 막아주던 건 좁은 케이스였다).


def filename_of(source_uri: str) -> str:
    """원본 파일명 — `source_uri` 의 마지막 path segment.

    `pipeline_file` 에 별도 `filename` 컬럼이 없어서 `source_uri` 에서 뽑는다.
    """
    path = parse(source_uri).path
    name = path.rsplit("/", 1)[-1]
    if not name:
        raise MalformedUri(f"파일명을 못 뽑았다 — 경로가 슬래시로 끝난다: {source_uri!r}")
    return name


def raw_uri(bucket: str, job_id: int, file_id: int, filename: str) -> str:
    """`s3://ardp/job/{job_id}/raw/{file_id}/{filename}`"""
    return build("s3", bucket, f"job/{job_id}/raw/{file_id}/{filename}")


def extract_uri(bucket: str, job_id: int, file_id: int, filename: str) -> str:
    """`s3://ardp/job/{job_id}/extract/{file_id}/{filename}`"""
    return build("s3", bucket, f"job/{job_id}/extract/{file_id}/{filename}")


def analyze_uri(bucket: str, job_id: int, file_id: int, filename: str) -> str:
    """`s3://ardp/job/{job_id}/analyze/{file_id}/{filename}`"""
    return build("s3", bucket, f"job/{job_id}/analyze/{file_id}/{filename}")


def job_bundle_uri(bucket: str, job_id: int) -> str:
    """`s3://ardp-bundle/job/{job_id}/bundle.tar.gz` — Job 단위 배포 (job_finalize).

    job_id 기반이라 결정론적이다. `job_finalize` 가 크래시 후 재시도해도
    같은 자리에 덮어쓴다 — 파일 단위 URI 가 file_id 기반인 것과 같은 이유다.
    """
    return build("s3", bucket, f"job/{job_id}/bundle.tar.gz")


def output_prefix(uri: str) -> str:
    """외주에 넘길 산출물 위치.

    버킷 없는 상대경로만 넘기면 **외주가 어느 버킷에 쓸지 규약에 없다** — 아직
    외주와 정한 바 없다. 여기서는 전체 URI 를 넘긴다 — `input_uri` 가 이미
    그 형태이므로 일관되고, 규약이 확정되면 이 함수 하나만 고치면 된다.
    """
    return uri

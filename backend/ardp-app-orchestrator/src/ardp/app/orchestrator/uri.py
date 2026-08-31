"""URI 규칙 — 위치는 언제나 **완전한 URI** 로 저장

    s3://ardp/job/{job_id}/{component_id}/{run_id}/

- 버킷·호스트를 설정에서 «조립»하지 않음. 조립하면 과거 행이 어느 버킷인지 알 수 없음
- 계보는 「지금 설정으로 계산하면 어디일 것」이 아니라 **「실제로 여기에 썼다」**
- authority 의 뜻은 컬럼마다 다름 — `source_uri`·`delivered_uri` 는 커넥션 이름,
  run 의 `output_uri` 는 버킷
- 계보에는 `s3://`, 컨테이너에는 `http(s)://` (`to_http` · `from_http`)
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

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


def bundle_uri(bucket: str, job_id: int) -> str:
    """`s3://ardp/job/{job_id}/bundle.tar.gz` — Job 단위 번들.

    `job_id` 기반이라 결정론적이다. 배리어가 크래시 후 재시도해도 같은 자리에
    덮어쓴다 — run 단위 URI 가 `run_id` 기반인 것과 같은 이유다.

    **여기까지가 `ardp-packager` 의 일이다.** 이 자리에서 집어 목적지로 보내는 것은
    `ardp-connector` 의 outbound connection 이 한다.
    """
    return build("s3", bucket, f"job/{job_id}/bundle.tar.gz")


# ── 컨테이너가 보는 주소 ─────────────────────────────────────────────
# **계보에는 `s3://` 를, 컨테이너에는 `http(s)://` 를 준다**.
#
# SeaweedFS 의 S3 게이트웨이는 filer 네임스페이스 «위»에 있어서 두 주소는 같은
# 바이트를 가리킨다 — 그래서 이 변환은 «복사»가 아니라 문자열 변환이다.
#
# 컨테이너에 `s3://` 를 주면 그때부터 엔드포인트·액세스키·리전·SDK 를 알아야 하고,
# 지금 자격증명은 버킷 «전부»를 여는 열쇠다. 반대로 계보에 호스트가 박힌 주소를
# 남기면 그 행은 「그때 그 환경에서만」 뜻이 통한다.


def to_http(uri: str, filer_base: str) -> str:
    """`s3://` 를 컨테이너가 받을 HTTP 주소로 편다.

    `filer_base` 는 `http://seaweedfs:8888/buckets` 형태다 — 버킷 «위»까지다.
    """
    parsed = parse(uri)
    if parsed.scheme != "s3":
        raise MalformedUri(f"s3 URI 가 아니다: {uri!r}")
    return f"{filer_base.rstrip('/')}/{parsed.bucket}{parsed.path}"


def from_http(url: str, filer_base: str) -> str:
    """컨테이너가 돌려준 HTTP 주소를 `s3://` 로 접는다.

    **뿌리를 벗어난 주소는 거절한다.** 컨테이너가 엉뚱한 자리에 쓰고 그 주소를
    돌려주는 것을 여기서 막는다 — 자격증명을 안 넘기는 대신 이 검사가 있다.
    """
    base = filer_base.rstrip("/")
    if not url.startswith(base + "/"):
        raise MalformedUri(f"우리가 준 자리 밖이다: {url!r} (뿌리: {base!r})")
    rest = url[len(base) + 1 :]
    bucket, _, key = rest.partition("/")
    if not bucket or not key:
        raise MalformedUri(f"버킷과 키를 못 뽑았다: {url!r}")
    return build("s3", bucket, key)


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
    "from_http",
    "job_prefix",
    "parse",
    "run_prefix",
    "to_http",
    "under",
]

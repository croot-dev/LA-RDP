# ardp-packager 발행(publishing) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** publishing run 이 오면 봉인한 tar.gz 를 S3 에서 스트리밍으로 읽어 Job 의 목적지 FTP `base_path` 밑에 기존 파일 삭제 → 정식 이름 STOR → 크기 확인 순서로 올리고, `.sha256` 파일을 마지막에 올린다.

**Architecture:** 목적지 해석(`destination.py`), FTP 전송(`ftp.py`), 발행 순서 조립(`publish.py`)을 나눈다. 접속 정보는 `db.py` 에 `job_connection()` 을 추가해 `ardp.orc_job_connection` 복사본에서 읽는다. `service.py` 의 임시 `_publish` 를 `publish()` 호출로 바꾼다.

**Tech Stack:** Python 3.11, 표준 `ftplib`, psycopg 3, boto3, FastAPI, pytest, 테스트 전용 `pyftpdlib`.

**Spec:** `docs/superpowers/specs/2026-10-13-packager-publishing-design.md`

## Global Constraints

- 봉인 계획(`docs/superpowers/plans/2026-10-13-packager-bundling.md`)의 Global Constraints 를 그대로 따른다(설정 · import · 문체 · 커밋 규칙).
- 목적지에는 `{job_id}_{run_id}.tar.gz` 와 `{job_id}_{run_id}.tar.gz.sha256` 만 놓는다. 위치는 `base_path` 바로 밑이다.
- `.sha256` 내용은 `{64자 해시}  {job_id}_{run_id}.tar.gz\n` 한 줄이다.
- 업로드 순서는 기존 `.sha256` DELE → 기존 tar.gz DELE(550 무시) → 정식 이름 STOR(바이너리) → SIZE 확인(다르면 삭제 후 실패) → `.sha256` STOR. 이름 바꾸기(RNFR/RNTO)와 임시 이름은 쓰지 않는다. pure-ftpd 기본 이미지(`-G`)가 이름 바꾸기를 금지하기 때문이다.
- 목적지 유형은 `ftp` 만. 접속 정보는 `orc_job_connection` 의 `connection_type` · `config`(host · port=21 · base_path · username · is_passive=true) · `secret`.
- 비밀번호는 로그 · 콜백 · `published.json` 어디에도 쓰지 않는다.
- 패키저 안에서 재시도하지 않는다. 실패는 `FAILED` 콜백으로 보고한다.
- FTP 테스트는 `tests/integration/` 에 두고 `pyftpdlib` 가 없으면 skip 한다. CI 명령에는 `pyftpdlib` 를 넣지 않는다.

## Review Focus

- 목적지 `base_path` 폴더가 FTP 서버에 없다 → 아무 파일도 남기지 않고 `목적지 쓰기 실패` 로 보고해야 한다 (Task 3 `test_missing_base_path_is_a_write_failure`).
- 접속 정보의 비밀번호가 실패 사유 · 콜백 · `published.json` 에 섞여 나간다 → 어디에도 없어야 한다 (Task 4 `test_secret_never_leaves_the_packager`).
- `parameters.job_connection_id` 가 없거나 숫자가 아니다(`None`, `True`, `"12"`) → `목적지 접속 정보 없음` 으로 보고해야 한다 (Task 4 `test_missing_or_invalid_job_connection_id`).
- S3 에서 tar.gz 를 읽다가 도중에 끊긴다 → 목적지에 반쯤 쓴 파일을 남기지 않고 `입력 팩 읽기 실패` 로 보고해야 한다 (Task 3 `test_source_failure_removes_the_partial_file`).
- 이전 발행이 남긴 tar.gz 와 `.sha256` 이 이미 있다 → 두 파일 모두 새 내용으로 바뀌어야 한다 (Task 3 `test_existing_file_is_replaced`).

---

## File Structure

| 파일 | 변경 | 책임 |
|---|---|---|
| `backend/ardp-packager/src/storage.py` | 수정 | `size(uri)` 추가 |
| `backend/ardp-packager/src/destination.py` | 신규 | `FtpTarget`, `ftp_target()`, `UnsupportedDestination` |
| `backend/ardp-packager/src/db.py` | 수정 | `JOB_CONNECTION_SQL`, `ConnectionNotFound`, `Database.job_connection()`, `REQUIRED_COLUMNS["orc_job_connection"]` |
| `backend/ardp-packager/src/ftp.py` | 신규 | `FtpUploader`(컨텍스트 관리자, `put()`), `DeliveryError`, `SourceReadError` |
| `backend/ardp-packager/src/publish.py` | 신규 | `publish()`, `Published`, `PublishFailed`, `publish_status()` |
| `backend/ardp-packager/src/service.py` | 수정 | `_publish` 교체 |
| `backend/ardp-packager/tests/unit/test_destination.py` · `test_publish.py` | 신규 | 단위 |
| `backend/ardp-packager/tests/unit/test_storage.py` · `test_service_surface.py` · `packager_rows.py` | 수정 | `size`, 발행 API, `FakeSource.job_connection` |
| `backend/ardp-packager/tests/integration/test_db_query.py` | 수정 | `job_connection` 조회 |
| `backend/ardp-packager/tests/integration/test_ftp_upload.py` | 신규 | pyftpdlib 실서버 |
| 문서 | 수정 | `contracts/interface.md` · `contracts/component-surface.md` · `backend/ardp-app-orchestrator/docs/schema.md` · 봉인 설계서 §7 |

`PYTEST <경로>` 는 아래 명령이다(루트에서).

```bash
UV_PROJECT_ENVIRONMENT="backend/ardp-packager/.venv" \
  uv run --package ardp-packager --with pytest pytest <경로> -q
```

FTP 테스트는 `--with pyftpdlib` 를 더 붙인다(`PYTEST_FTP <경로>`).

---

### Task 1: 저장소 크기 조회와 목적지 설정 해석

**Files:**
- Modify: `backend/ardp-packager/src/storage.py`
- Create: `backend/ardp-packager/src/destination.py`
- Test: `backend/ardp-packager/tests/unit/test_storage.py`, `backend/ardp-packager/tests/unit/test_destination.py`

**Interfaces:**
- Consumes: 없음
- Produces:
  - `Storage.size(uri) -> int` (없으면 예외), `S3Storage.size`, `MemoryStorage.size`(없으면 `KeyError`)
  - `UnsupportedDestination(ValueError)`
  - `FtpTarget(host, port, base_path, username, password, is_passive)` — `password` 는 `repr` 에 나오지 않는다. 속성 `display -> str` (`ftp://host:port/base_path`, 끝 슬래시 없음)
  - `ftp_target(connection_type: str, config: dict | None, secret: str | None) -> FtpTarget`

- [ ] **Step 1: 실패하는 테스트 작성**

`backend/ardp-packager/tests/unit/test_storage.py` 끝에 추가한다.

```python


def test_memory_storage_reports_object_size() -> None:
    store = MemoryStorage()
    store.put("s3://ardp/a.bin", b"12345")

    assert store.size("s3://ardp/a.bin") == 5
```

`backend/ardp-packager/tests/unit/test_destination.py`:

```python
"""목적지 접속 정보 복사본을 FTP 설정으로 해석하는지 확인한다."""

from __future__ import annotations

import pytest
from ardp_packager.destination import UnsupportedDestination, ftp_target

CONFIG = {"host": "ftp.example", "port": 2121, "base_path": "/incoming/data/", "username": "u"}


def test_ftp_config_is_read_with_defaults() -> None:
    target = ftp_target("ftp", {"host": "h", "base_path": "/in", "username": "u"}, "pw")

    assert (target.host, target.port, target.base_path, target.username) == ("h", 21, "/in", "u")
    assert target.password == "pw" and target.is_passive is True


def test_display_never_shows_the_password() -> None:
    target = ftp_target("ftp", CONFIG, "s3cret-pw")

    assert target.display == "ftp://ftp.example:2121/incoming/data"
    assert "s3cret-pw" not in repr(target)


def test_a_missing_secret_is_an_empty_password() -> None:
    assert ftp_target("ftp", CONFIG, None).password == ""


def test_non_ftp_destination_is_refused() -> None:
    with pytest.raises(UnsupportedDestination, match="postgres"):
        ftp_target("postgres", CONFIG, "pw")


def test_missing_fields_are_named() -> None:
    with pytest.raises(UnsupportedDestination, match="base_path, username"):
        ftp_target("ftp", {"host": "h"}, "pw")


def test_display_normalizes_a_relative_base_path() -> None:
    target = ftp_target("ftp", {"host": "h", "base_path": "incoming/data/", "username": "u"}, None)

    assert target.display == "ftp://h:21/incoming/data"
```

- [ ] **Step 2: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_storage.py backend/ardp-packager/tests/unit/test_destination.py`
Expected: FAIL — `AttributeError: 'MemoryStorage' object has no attribute 'size'`, `ModuleNotFoundError: No module named 'ardp_packager.destination'`

- [ ] **Step 3: 구현**

`backend/ardp-packager/src/storage.py` 에서 `Storage` 프로토콜의 `def open(...)` 줄 아래에 추가한다.

```python
    def size(self, uri: str) -> int: ...
```

`S3Storage` 의 `open` 메서드 아래에 추가한다.

```python
    def size(self, uri: str) -> int:
        bucket, key = split(uri)
        return int(self._client.head_object(Bucket=bucket, Key=key)["ContentLength"])
```

`MemoryStorage` 의 `open` 메서드 아래에 추가한다.

```python
    def size(self, uri: str) -> int:
        return len(self.objects[uri])
```

`backend/ardp-packager/src/destination.py`:

```python
"""목적지 접속 정보 해석. `orc_job_connection` 복사본을 FTP 설정으로 바꾼다 (발행 설계서 §3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

_REQUIRED = ("host", "base_path", "username")


class UnsupportedDestination(ValueError):
    """FTP 가 아니거나 필수 설정이 없다."""


@dataclass(frozen=True)
class FtpTarget:
    """목적지 FTP 하나. 설정 모양은 커넥터 `FtpConfig` 와 같다."""

    host: str
    port: int
    base_path: str
    username: str
    password: str = field(repr=False)
    is_passive: bool = True

    @property
    def display(self) -> str:
        """로그와 기록에 쓰는 주소. 비밀번호는 넣지 않는다."""
        path = "/" + self.base_path.strip("/") if self.base_path.strip("/") else ""
        return f"ftp://{self.host}:{self.port}{path}"


def ftp_target(
    connection_type: str, config: dict[str, Any] | None, secret: str | None
) -> FtpTarget:
    if connection_type != "ftp":
        raise UnsupportedDestination(f"목적지 유형 {connection_type!r} 는 지원하지 않는다")
    values = config or {}
    missing = [key for key in _REQUIRED if not values.get(key)]
    if missing:
        raise UnsupportedDestination(f"목적지 설정 누락: {', '.join(missing)}")
    return FtpTarget(
        host=str(values["host"]),
        port=int(values.get("port") or 21),
        base_path=str(values["base_path"]),
        username=str(values["username"]),
        password=secret or "",
        is_passive=bool(values.get("is_passive", True)),
    )


__all__ = ["FtpTarget", "UnsupportedDestination", "ftp_target"]
```

- [ ] **Step 4: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests/unit`
Expected: 전부 PASS (새 테스트 6건 포함)

- [ ] **Step 5: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/storage.py backend/ardp-packager/src/destination.py backend/ardp-packager/tests/unit/test_storage.py backend/ardp-packager/tests/unit/test_destination.py
git commit   # 예: "feat : 패키저 발행 목적지 설정 해석 추가"
```

---

### Task 2: 목적지 접속 정보 복사본 조회

**Files:**
- Modify: `backend/ardp-packager/src/db.py`
- Test: `backend/ardp-packager/tests/integration/test_db_query.py`

**Interfaces:**
- Consumes: 없음
- Produces:
  - `JOB_CONNECTION_SQL: str`
  - `ConnectionNotFound(LookupError)`
  - `Database.job_connection(job_connection_id: int) -> tuple[str, dict, str | None]` — `(connection_type, config, secret)`
  - `REQUIRED_COLUMNS["orc_job_connection"] = ("job_connection_id", "connection_type", "config", "secret")`

- [ ] **Step 1: 실패하는 테스트 작성**

`backend/ardp-packager/tests/integration/test_db_query.py` 의 import 를 바꾸고 끝에 테스트를 추가한다.

```python
from ardp_packager.db import ConnectionNotFound, Database, JobNotFound
```

```python


def test_job_connection_returns_the_destination_copy(postgres_dsn, db, make_job) -> None:
    from psycopg.types.json import Json

    job = make_job()
    row = db.execute(
        "INSERT INTO ardp.orc_job_connection"
        " (job_id, direction_type, connection_nm, connection_type, config, secret)"
        " VALUES (%s, 'destination', 'ftp.example:21', 'ftp', %s, 'pw')"
        " RETURNING job_connection_id",
        (job, Json({"host": "ftp.example", "base_path": "/in", "username": "u"})),
    ).fetchone()
    database = Database(postgres_dsn)

    assert database.job_connection(int(row["job_connection_id"])) == (
        "ftp",
        {"host": "ftp.example", "base_path": "/in", "username": "u"},
        "pw",
    )
    with pytest.raises(ConnectionNotFound):
        database.job_connection(int(row["job_connection_id"]) + 1000)
```

- [ ] **Step 2: 실패 확인**

테스트 DB 를 띄운 상태여야 한다(`backend/ardp-packager/.env.test` 주석).

Run: `PYTEST backend/ardp-packager/tests/integration/test_db_query.py`
Expected: FAIL — `ImportError: cannot import name 'ConnectionNotFound'`

- [ ] **Step 3: 구현**

`backend/ardp-packager/src/db.py` 에서:

`TITLE_SQL` 아래에 추가한다.

```python
#: 목적지 접속 정보 복사본. 커넥터가 수집할 때 같은 테이블을 같은 방식으로 읽는다.
JOB_CONNECTION_SQL = """
SELECT connection_type, config, secret
  FROM ardp.orc_job_connection
 WHERE job_connection_id = %(job_connection_id)s
"""
```

`REQUIRED_COLUMNS` 의 `"orc_run_edge": (...)` 줄 아래에 추가한다.

```python
    "orc_job_connection": ("job_connection_id", "connection_type", "config", "secret"),
```

`class JobNotFound` 아래에 추가한다.

```python
class ConnectionNotFound(LookupError):
    """`orc_job_connection` 에 없는 job_connection_id 다."""
```

`Database.job_title` 아래에 추가한다.

```python
    def job_connection(self, job_connection_id: int) -> tuple[str, dict[str, Any], str | None]:
        """`(connection_type, config, secret)`. 비밀번호가 담기므로 로그에 쓰지 않는다."""
        with self._connect() as conn:
            row = conn.execute(
                JOB_CONNECTION_SQL, {"job_connection_id": job_connection_id}
            ).fetchone()
        if row is None:
            raise ConnectionNotFound(f"모르는 job_connection_id: {job_connection_id}")
        return str(row["connection_type"]), dict(row["config"] or {}), row["secret"]
```

파일 위쪽 import 에 `from typing import Any` 를 추가하고, `__all__` 에 `"ConnectionNotFound"` 와 `"JOB_CONNECTION_SQL"` 을 추가한다.

- [ ] **Step 4: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests/integration/test_db_query.py`
Expected: 6건 PASS. `test_no_required_column_is_missing` 도 `orc_job_connection` 컬럼까지 확인하며 통과한다.

- [ ] **Step 5: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/db.py backend/ardp-packager/tests/integration/test_db_query.py
git commit   # 예: "feat : 패키저 목적지 접속 정보 조회 추가"
```

---

### Task 3: FTP 업로드 (기존 파일 삭제 → 정식 이름 STOR → 크기 확인)

**Files:**
- Create: `backend/ardp-packager/src/ftp.py`
- Test: `backend/ardp-packager/tests/integration/test_ftp_upload.py`

**Interfaces:**
- Consumes: Task 1 `FtpTarget`
- Produces:
  - `DeliveryError(RuntimeError)` — 메시지가 곧 콜백 사유다
  - `SourceReadError(RuntimeError)` — 입력 스트림 쪽 실패. `put()` 이 `DeliveryError("입력 팩 읽기 실패: …")` 로 바꾼다
  - `FtpUploader(target, *, timeout=30)` — `with FtpUploader(t) as up:` 진입 시 접속 · 로그인 · passive · `cwd(base_path)`, 제어 연결 TCP keepalive. `up.remove(name: str) -> None`(없으면 무시), `up.put(name: str, stream: BinaryIO, size: int) -> None`(기존 파일 삭제 후 STOR, 크기가 다르면 삭제 후 실패)

- [ ] **Step 1: 실패하는 테스트 작성**

`backend/ardp-packager/tests/integration/test_ftp_upload.py`:

```python
"""테스트 안에서 띄운 FTP 서버로 업로드 규칙을 확인한다. pyftpdlib 가 없으면 skip 한다."""

from __future__ import annotations

import io
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("pyftpdlib")

from ardp_packager.destination import FtpTarget  # noqa: E402
from ardp_packager.ftp import DeliveryError, FtpUploader, SourceReadError  # noqa: E402
from pyftpdlib.authorizers import DummyAuthorizer  # noqa: E402
from pyftpdlib.handlers import FTPHandler  # noqa: E402
from pyftpdlib.servers import FTPServer  # noqa: E402

USER, PASSWORD = "data_user", "hunter2"  # noqa: S105  테스트용 고정 비밀번호
NAME = "81_7c1e9a02-0000-4000-8000-000000000000.tar.gz"
DATA = b"line1\nline2\r\n\x00\xff" * 1000  # 줄바꿈 변환이 일어나면 내용이 달라진다


@pytest.fixture()
def server(tmp_path: Path) -> Iterator[tuple[Path, int]]:
    root = tmp_path / "ftp"
    (root / "수신 폴더").mkdir(parents=True)
    (root / "readonly").mkdir()
    authorizer = DummyAuthorizer()
    # 이름 바꾸기 권한(f)을 뺀다. pure-ftpd 기본 이미지(-G)처럼 RNFR/RNTO 를 거부하는 서버다.
    authorizer.add_user(USER, PASSWORD, str(root), perm="elradmw")
    authorizer.override_perm(USER, str(root / "readonly"), perm="elr")
    handler = type("Handler", (FTPHandler,), {"authorizer": authorizer})
    ftp_server = FTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=ftp_server.serve_forever, daemon=True)
    thread.start()
    try:
        yield root, ftp_server.address[1]
    finally:
        ftp_server.close_all()
        thread.join(timeout=5)


def _target(port: int, base_path: str = "/수신 폴더", password: str = PASSWORD) -> FtpTarget:
    return FtpTarget("127.0.0.1", port, base_path, USER, password, True)


def test_upload_lands_under_the_final_name(server) -> None:
    root, port = server

    with FtpUploader(_target(port)) as up:
        up.put(NAME, io.BytesIO(DATA), len(DATA))

    folder = root / "수신 폴더"
    assert (folder / NAME).read_bytes() == DATA
    assert [p.name for p in folder.iterdir()] == [NAME]


def test_existing_file_is_replaced(server) -> None:
    root, port = server
    folder = root / "수신 폴더"
    (folder / NAME).write_bytes(b"old pack")
    (folder / f"{NAME}.sha256").write_bytes(b"old hash")

    with FtpUploader(_target(port)) as up:
        up.put(NAME, io.BytesIO(DATA), len(DATA))
        up.put(f"{NAME}.sha256", io.BytesIO(b"new hash\n"), 9)

    assert (folder / NAME).read_bytes() == DATA
    assert (folder / f"{NAME}.sha256").read_bytes() == b"new hash\n"


def test_size_mismatch_removes_the_bad_file(server) -> None:
    root, port = server
    folder = root / "수신 폴더"
    (folder / NAME).write_bytes(b"old pack")

    with FtpUploader(_target(port)) as up, pytest.raises(DeliveryError, match="전송 크기 불일치"):
        up.put(NAME, io.BytesIO(DATA), len(DATA) + 1)

    assert list(folder.iterdir()) == []


def test_source_failure_removes_the_partial_file(server) -> None:
    root, port = server

    class Broken(io.RawIOBase):
        def readable(self) -> bool:
            return True

        def read(self, size: int = -1) -> bytes:
            raise SourceReadError("S3 연결이 끊겼다")

    with FtpUploader(_target(port)) as up, pytest.raises(DeliveryError, match="입력 팩 읽기 실패"):
        up.put(NAME, Broken(), 10)

    assert list((root / "수신 폴더").iterdir()) == []


def test_wrong_password_is_an_auth_failure(server) -> None:
    _, port = server

    with pytest.raises(DeliveryError, match="목적지 인증 실패") as caught:
        with FtpUploader(_target(port, password="wrong-pw")):
            pass
    assert "wrong-pw" not in str(caught.value)


def test_missing_base_path_is_a_write_failure(server) -> None:
    root, port = server

    with pytest.raises(DeliveryError, match="목적지 쓰기 실패"):
        with FtpUploader(_target(port, base_path="/없는 폴더")):
            pass
    assert sorted(p.name for p in root.iterdir()) == ["readonly", "수신 폴더"]


def test_read_only_folder_is_a_write_failure(server) -> None:
    root, port = server

    with FtpUploader(_target(port, base_path="/readonly")) as up:
        with pytest.raises(DeliveryError, match="목적지 쓰기 실패"):
            up.put(NAME, io.BytesIO(DATA), len(DATA))
    assert list((root / "readonly").iterdir()) == []


def test_unreachable_server_is_a_connect_failure() -> None:
    with pytest.raises(DeliveryError, match="목적지 접속 실패"):
        with FtpUploader(_target(1), timeout=2):
            pass


def test_connection_stays_usable_after_a_source_failure(server) -> None:
    root, port = server

    class Broken(io.RawIOBase):
        def readable(self) -> bool:
            return True

        def read(self, size: int = -1) -> bytes:
            raise SourceReadError("S3 연결이 끊겼다")

    with FtpUploader(_target(port)) as up:
        with pytest.raises(DeliveryError):
            up.put(NAME, Broken(), 10)
        up.put(NAME, io.BytesIO(DATA), len(DATA))  # 응답이 밀리면 여기서 실패한다

    assert (root / "수신 폴더" / NAME).read_bytes() == DATA


def test_remove_deletes_a_file_and_ignores_a_missing_one(server) -> None:
    root, port = server
    folder = root / "수신 폴더"
    (folder / f"{NAME}.sha256").write_bytes(b"old hash")

    with FtpUploader(_target(port)) as up:
        up.remove(f"{NAME}.sha256")
        up.remove(f"{NAME}.sha256")  # 두 번째는 없는 파일이다

    assert list(folder.iterdir()) == []


def test_control_connection_uses_tcp_keepalive(server) -> None:
    import socket

    _, port = server

    with FtpUploader(_target(port)) as up:
        sock = up._connection().sock
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE) != 0


def test_failure_midway_removes_the_partial_file(server) -> None:
    root, port = server

    class Partial(io.RawIOBase):
        def __init__(self) -> None:
            self.calls = 0

        def readable(self) -> bool:
            return True

        def read(self, size: int = -1) -> bytes:
            self.calls += 1
            if self.calls > 2:
                raise SourceReadError("S3 연결이 도중에 끊겼다")
            return b"x" * 4096

    with FtpUploader(_target(port)) as up, pytest.raises(DeliveryError, match="입력 팩 읽기 실패"):
        up.put(NAME, Partial(), 100_000)

    assert list((root / "수신 폴더").iterdir()) == []
```

- [ ] **Step 2: 실패 확인**

Run: `PYTEST_FTP backend/ardp-packager/tests/integration/test_ftp_upload.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'ardp_packager.ftp'`
Run: `PYTEST backend/ardp-packager/tests/integration/test_ftp_upload.py` (`pyftpdlib` 없이)
Expected: 1 skipped

- [ ] **Step 3: 구현**

`backend/ardp-packager/src/ftp.py`:

```python
"""FTP 전송. 기존 파일을 지우고 정식 이름으로 올린 뒤 크기를 확인한다 (발행 설계서 §2.1).

커넥터의 FTP 드라이버는 import 할 수 없어 표준 `ftplib` 로 따로 구현한다.
반드시 바이너리 모드(`storbinary`)로 보낸다. ASCII 모드는 줄바꿈을 바꿔 파일을 손상시킨다.
"""

from __future__ import annotations

import ftplib
import logging
import socket
from typing import BinaryIO

from .destination import FtpTarget

TIMEOUT = 30
#: STOR 한 번에 보내는 크기. 기본값(8KB)은 수 GB 팩에 너무 작다.
BLOCK_SIZE = 1024 * 1024
log = logging.getLogger("ardp-packager")


class DeliveryError(RuntimeError):
    """전송 실패. 메시지를 그대로 콜백 사유로 쓴다. 비밀번호를 담지 않는다."""


class SourceReadError(RuntimeError):
    """입력 스트림(S3)을 읽다가 실패했다."""


class FtpUploader:
    """`with` 로 접속하고 `put()` 으로 파일을 올린다."""

    def __init__(self, target: FtpTarget, *, timeout: float = TIMEOUT) -> None:
        self._target = target
        self._timeout = timeout
        self._ftp: ftplib.FTP | None = None
        #: 응답이 밀렸을 수 있는 상태. 닫을 때 QUIT 응답을 기다리지 않는다.
        self._broken = False

    def __enter__(self) -> FtpUploader:
        target = self._target
        ftp = ftplib.FTP(timeout=self._timeout)
        try:
            ftp.connect(target.host, target.port)
        except (OSError, ftplib.Error) as exc:
            raise DeliveryError(f"목적지 접속 실패: {target.display}: {exc}") from exc
        try:
            try:
                ftp.login(target.username, target.password)
            except ftplib.error_perm as exc:
                if str(exc).startswith("530"):
                    raise DeliveryError(f"목적지 인증 실패: {target.display}") from None
                raise DeliveryError(f"목적지 접속 실패: {target.display}: {exc}") from None
            except (OSError, ftplib.Error) as exc:
                raise DeliveryError(f"목적지 접속 실패: {target.display}: {exc}") from exc
            _keepalive(ftp.sock)
            ftp.set_pasv(target.is_passive)
            try:
                ftp.cwd(target.base_path)
            except (OSError, ftplib.Error) as exc:
                raise DeliveryError(f"목적지 쓰기 실패: {target.display}: {exc}") from exc
        except BaseException:
            _close(ftp)
            raise
        self._ftp = ftp
        return self

    def __exit__(self, *exc: object) -> None:
        if self._ftp is not None:
            if self._broken:
                self._ftp.close()
            else:
                _close(self._ftp)
            self._ftp = None

    def remove(self, name: str) -> None:
        """`name` 을 지운다. 없으면(550) 그대로 둔다."""
        try:
            self._connection().delete(name)
        except ftplib.error_perm as exc:
            if not str(exc).startswith("550"):
                raise DeliveryError(f"목적지 쓰기 실패: {name}: {exc}") from exc
        except (OSError, ftplib.Error) as exc:
            raise DeliveryError(f"목적지 쓰기 실패: {name}: {exc}") from exc

    def put(self, name: str, stream: BinaryIO, size: int) -> None:
        """`name` 으로 `stream` 을 올린다. 기존 파일은 지우고 정식 이름으로 바로 쓴다.

        이름 바꾸기(RNFR/RNTO)를 쓰지 않는다. pure-ftpd 기본 이미지(`-G`)처럼 막아 둔 서버가 있다.
        수신 측은 `.sha256` 이 있을 때만 완성으로 본다 (발행 설계서 §2.1).
        """
        ftp = self._connection()
        self.remove(name)
        try:
            ftp.storbinary(f"STOR {name}", stream, blocksize=BLOCK_SIZE)
        except SourceReadError as exc:
            # 전송 도중에 끊기면 서버의 완료 응답이 제어 연결에 남는다.
            # 먼저 읽지 않으면 이후 명령의 응답이 한 칸씩 밀린다.
            _drain(ftp)
            self._discard(name)
            raise DeliveryError(f"입력 팩 읽기 실패: {exc}") from exc
        except (OSError, ftplib.Error) as exc:
            # 전송 중 오류면 응답이 밀렸을 수 있다. 닫을 때 QUIT 응답을 기다리지 않는다.
            self._broken = True
            self._discard(name)
            raise DeliveryError(f"목적지 쓰기 실패: {name}: {exc}") from exc
        try:
            sent = ftp.size(name)
        except (OSError, ftplib.Error) as exc:
            self._discard(name)
            raise DeliveryError(f"전송 크기 확인 실패: {name}: {exc}") from exc
        if sent != size:
            self._discard(name)
            raise DeliveryError(f"전송 크기 불일치: {name}: 기대 {size}, 실제 {sent}")

    def _connection(self) -> ftplib.FTP:
        if self._ftp is None:
            raise RuntimeError("FtpUploader 는 with 블록 안에서만 쓴다")
        return self._ftp

    def _discard(self, name: str) -> None:
        try:
            self._connection().delete(name)
        except Exception:  # noqa: BLE001  원래 실패 사유를 가리지 않는다
            log.warning("실패한 파일 삭제 실패 %s/%s", self._target.display, name)


def _keepalive(sock: socket.socket | None) -> None:
    """제어 연결에 TCP keepalive 를 건다. 큰 파일을 보내는 동안 유휴 연결로 끊기지 않게 한다."""
    if sock is None:
        return
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for option, value in (("TCP_KEEPIDLE", 60), ("TCP_KEEPINTVL", 30), ("TCP_KEEPCNT", 5)):
        if hasattr(socket, option):  # 리눅스 전용 옵션이다
            sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), value)


def _drain(ftp: ftplib.FTP) -> None:
    try:
        ftp.voidresp()
    except Exception:  # noqa: BLE001  응답이 오류여도 다음 명령을 위해 비우기만 한다
        pass


def _close(ftp: ftplib.FTP) -> None:
    try:
        ftp.quit()
    except Exception:  # noqa: BLE001
        ftp.close()


__all__ = ["BLOCK_SIZE", "TIMEOUT", "DeliveryError", "FtpUploader", "SourceReadError"]
```

- [ ] **Step 4: 통과 확인**

Run: `PYTEST_FTP backend/ardp-packager/tests/integration/test_ftp_upload.py`
Expected: 12건 PASS

- [ ] **Step 5: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/ftp.py backend/ardp-packager/tests/integration/test_ftp_upload.py
git commit   # 예: "feat : 패키저 FTP 업로드 추가"
```

---

### Task 4: 발행 순서 조립

**Files:**
- Create: `backend/ardp-packager/src/publish.py`
- Modify: `backend/ardp-packager/tests/unit/packager_rows.py` (`FakeSource.job_connection`, `FakeFtp`)
- Test: `backend/ardp-packager/tests/unit/test_publish.py`

**Interfaces:**
- Consumes: Task 1 `ftp_target` · `UnsupportedDestination` · `FtpTarget` · `Storage.size`, Task 2 `ConnectionNotFound`, Task 3 `FtpUploader` · `DeliveryError` · `SourceReadError`, 봉인의 `archive.digest_of`
- Produces:
  - `ConnectionSource` 프로토콜: `job_connection(job_connection_id) -> tuple[str, dict, str | None]`
  - `PublishFailed(RuntimeError)` — 메시지가 곧 콜백 사유
  - `Published(record_uri: str, record: dict, record_bytes: bytes, steps: list[dict])`
  - `publish(input_uri, output_uri, parameters, source, storage, *, clock=_now, connect=FtpUploader) -> Published`
  - `publish_status(published: Published) -> str` (콜백 `status_msg`)
  - 테스트 도우미: `FakeSource(rows, title=, connections=)` 와 `FakeFtp`

- [ ] **Step 1: 테스트 도우미 갱신**

`backend/ardp-packager/tests/unit/packager_rows.py` 의 `FakeSource` 를 아래로 바꾸고 `FakeFtp` 를 추가한다.

```python
class FakeSource:
    def __init__(
        self,
        rows: list[RunRow],
        title: str = "2026 보고서",
        connections: dict[int, tuple[str, dict, str | None]] | None = None,
    ) -> None:
        self.rows = rows
        self.title = title
        self.connections = connections or {}

    def job_title(self, job_id: int) -> str:
        return self.title

    def runs(self, job_id: int) -> Iterator[RunRow]:
        yield from self.rows

    def job_connection(self, job_connection_id: int) -> tuple[str, dict, str | None]:
        from ardp_packager.db import ConnectionNotFound

        if job_connection_id not in self.connections:
            raise ConnectionNotFound(f"모르는 job_connection_id: {job_connection_id}")
        return self.connections[job_connection_id]


class FakeFtp:
    """`FtpUploader` Fake. 올린 파일을 메모리에 남기고, 지정하면 실패를 낸다."""

    def __init__(self, fail: Exception | None = None) -> None:
        self.files: dict[str, bytes] = {}
        self.calls: list[tuple[str, str]] = []
        self.target = None
        self.fail = fail

    def __call__(self, target):
        self.target = target
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        pass

    def remove(self, name: str) -> None:
        self.calls.append(("remove", name))
        self.files.pop(name, None)

    def put(self, name: str, stream, size: int) -> None:
        self.calls.append(("put", name))
        if self.fail is not None:
            raise self.fail
        data = stream.read()
        assert len(data) == size
        self.files[name] = data
```

- [ ] **Step 2: 실패하는 테스트 작성**

`backend/ardp-packager/tests/unit/test_publish.py`:

```python
"""발행 순서와 실패 사유, 기록 내용을 확인한다. FTP 는 Fake 를 쓴다."""

from __future__ import annotations

import hashlib
import json

import pytest
from ardp_packager.ftp import DeliveryError
from ardp_packager.publish import PublishFailed, publish, publish_status
from ardp_packager.storage import MemoryStorage
from packager_rows import T0, FakeFtp, FakeSource

NAME = "81_7c1e9a02-0000-4000-8000-000000000000.tar.gz"
PACK = f"s3://ardp/job/81/7/7c1e9a02-0000-4000-8000-000000000000/{NAME}"
OUT = "s3://ardp/job/81/7/bbbbbbbb-0000-4000-8000-000000000000/"
DATA = b"tar.gz bytes"
SECRET = "s3cret-pw"
FTP_CONFIG = {"host": "ftp.example", "port": 21, "base_path": "/in", "username": "u"}


def _setup(connections=None):
    store = MemoryStorage()
    store.put(PACK, DATA)
    source = FakeSource(
        [], connections={12: ("ftp", FTP_CONFIG, SECRET)} if connections is None else connections
    )
    return store, source


def _publish(store, source, ftp, parameters=None):
    return publish(
        PACK,
        OUT,
        {"job_connection_id": 12} if parameters is None else parameters,
        source,
        store,
        clock=lambda: T0,
        connect=ftp,
    )


def test_pack_and_hash_file_are_delivered() -> None:
    store, source = _setup()
    ftp = FakeFtp()

    published = _publish(store, source, ftp)

    digest = hashlib.sha256(DATA).hexdigest()
    assert ftp.files == {NAME: DATA, f"{NAME}.sha256": f"{digest}  {NAME}\n".encode()}
    assert list(ftp.files) == [NAME, f"{NAME}.sha256"], "tar.gz 를 먼저 올려야 한다"
    assert ftp.target.base_path == "/in"
    assert published.record == {
        "pack_uri": PACK,
        "destination": f"ftp://ftp.example:21/in/{NAME}",
        "job_connection_id": 12,
        "bytes": len(DATA),
        "sha256": f"sha256:{digest}",
        "delivered_at": T0.isoformat(timespec="seconds"),
    }
    assert store.objects[OUT + "published.json"] == published.record_bytes


def test_callback_status_follows_lineage_info() -> None:
    store, source = _setup()
    published = _publish(store, source, FakeFtp())

    body = json.loads(publish_status(published))

    assert body["outputs"][0]["uri"] == OUT + "published.json"
    assert body["outputs"][0]["role"] == "primary"
    assert body["inputs"] == [
        {"uri": PACK, "bytes": len(DATA), "sha256": published.record["sha256"]}
    ]
    assert [s["name"] for s in body["steps"]] == ["connect", "upload"]


def test_input_that_is_not_a_pack_is_refused() -> None:
    store, source = _setup()

    with pytest.raises(PublishFailed, match="입력 팩 없음"):
        publish(
            OUT + "manifest.json", OUT, {"job_connection_id": 12}, source, store, connect=FakeFtp()
        )


def test_missing_pack_object_is_refused() -> None:
    store, source = _setup()
    del store.objects[PACK]

    with pytest.raises(PublishFailed, match="입력 팩 없음"):
        _publish(store, source, FakeFtp())


@pytest.mark.parametrize(
    "parameters",
    [{}, {"job_connection_id": None}, {"job_connection_id": True}, {"job_connection_id": "12"}],
)
def test_missing_or_invalid_job_connection_id(parameters) -> None:
    store, source = _setup()

    with pytest.raises(PublishFailed, match="목적지 접속 정보 없음"):
        _publish(store, source, FakeFtp(), parameters)


def test_unknown_job_connection_is_refused() -> None:
    store, source = _setup(connections={})

    with pytest.raises(PublishFailed, match="목적지 접속 정보 없음"):
        _publish(store, source, FakeFtp())


def test_non_ftp_destination_is_refused() -> None:
    store, source = _setup(connections={12: ("postgres", {}, None)})

    with pytest.raises(PublishFailed, match="지원하지 않는 목적지"):
        _publish(store, source, FakeFtp())


def test_delivery_error_becomes_the_reason_and_nothing_is_recorded() -> None:
    store, source = _setup()

    with pytest.raises(PublishFailed, match="목적지 인증 실패"):
        _publish(
            store, source, FakeFtp(fail=DeliveryError("목적지 인증 실패: ftp://ftp.example:21/in"))
        )
    assert OUT + "published.json" not in store.objects


def test_secret_never_leaves_the_packager() -> None:
    store, source = _setup()
    published = _publish(store, source, FakeFtp())

    assert SECRET not in published.record_bytes.decode()
    assert SECRET not in publish_status(published)


def test_old_hash_file_is_removed_before_the_pack_is_replaced() -> None:
    store, source = _setup()
    ftp = FakeFtp()

    _publish(store, source, ftp)

    assert ftp.calls[:2] == [("remove", f"{NAME}.sha256"), ("put", NAME)]
```

- [ ] **Step 3: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_publish.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'ardp_packager.publish'`

- [ ] **Step 4: 구현**

`backend/ardp-packager/src/publish.py`:

```python
"""발행. 봉인한 tar.gz 를 목적지 FTP 로 보낸다 (발행 설계서 §4)."""

from __future__ import annotations

import hashlib
import io
import json
import re
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, BinaryIO, Protocol

from .archive import digest_of
from .db import ConnectionNotFound
from .destination import UnsupportedDestination, ftp_target
from .ftp import DeliveryError, FtpUploader, SourceReadError
from .storage import Storage

_PACK = re.compile(r"^s3://.+/(?P<name>\d+_[0-9a-f-]{36}\.tar\.gz)$")
_RECORD = "published.json"


class ConnectionSource(Protocol):
    def job_connection(self, job_connection_id: int) -> tuple[str, dict[str, Any], str | None]: ...


class PublishFailed(RuntimeError):
    """발행 실패. 메시지를 그대로 콜백 사유로 쓴다."""


@dataclass(frozen=True)
class Published:
    record_uri: str
    record: dict[str, Any]
    record_bytes: bytes
    steps: list[dict[str, Any]]


class _HashingSource:
    """S3 스트림을 읽으며 sha256 을 계산한다. 읽기 실패는 `SourceReadError` 로 바꾼다."""

    def __init__(self, body: BinaryIO) -> None:
        self._body = body
        self._hash = hashlib.sha256()

    def read(self, size: int = -1) -> bytes:
        try:
            data = self._body.read(size)
        except Exception as exc:  # noqa: BLE001  어떤 읽기 오류든 입력 쪽 실패로 분류한다
            raise SourceReadError(f"{type(exc).__name__}: {exc}") from exc
        self._hash.update(data)
        return data

    @property
    def hexdigest(self) -> str:
        return self._hash.hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def publish(
    input_uri: str,
    output_uri: str,
    parameters: dict[str, Any],
    source: ConnectionSource,
    storage: Storage,
    *,
    clock: Callable[[], datetime] = _now,
    connect: Callable[..., Any] = FtpUploader,
) -> Published:
    """입력 tar.gz 와 `.sha256` 을 목적지에 올리고 `published.json` 을 남긴다.

    Raises:
        PublishFailed: 입력 · 접속 정보 · 전송 실패. 메시지가 콜백 사유다.
    """
    match = _PACK.match(input_uri)
    if not match:
        raise PublishFailed(f"입력 팩 없음: tar.gz 가 아니다: {input_uri}")
    name = match["name"]
    try:
        size = storage.size(input_uri)
    except Exception as exc:  # noqa: BLE001
        raise PublishFailed(f"입력 팩 없음: {input_uri}: {type(exc).__name__}") from exc

    connection_id = parameters.get("job_connection_id")
    if not isinstance(connection_id, int) or isinstance(connection_id, bool):
        raise PublishFailed("목적지 접속 정보 없음: parameters.job_connection_id 가 없다")
    try:
        connection_type, config, secret = source.job_connection(connection_id)
    except ConnectionNotFound as exc:
        raise PublishFailed(f"목적지 접속 정보 없음: {exc}") from exc
    try:
        target = ftp_target(connection_type, config, secret)
    except UnsupportedDestination as exc:
        raise PublishFailed(f"지원하지 않는 목적지: {exc}") from exc

    connect_started = clock()
    try:
        with connect(target) as uploader:
            upload_started = clock()
            # 이전 .sha256 이 남아 있으면 tar.gz 를 바꾸는 동안 완성 신호로 보인다. 먼저 지운다.
            uploader.remove(f"{name}.sha256")
            with closing(storage.open(input_uri)) as body:
                reader = _HashingSource(body)
                uploader.put(name, reader, size)
            line = f"{reader.hexdigest}  {name}\n".encode()
            uploader.put(f"{name}.sha256", io.BytesIO(line), len(line))
            done = clock()
    except DeliveryError as exc:
        raise PublishFailed(str(exc)) from exc

    record = {
        "pack_uri": input_uri,
        "destination": f"{target.display}/{name}",
        "job_connection_id": connection_id,
        "bytes": size,
        "sha256": f"sha256:{reader.hexdigest}",
        "delivered_at": done.isoformat(timespec="seconds"),
    }
    record_bytes = json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8")
    record_uri = output_uri + _RECORD
    storage.put(record_uri, record_bytes)
    steps = [
        _step("connect", connect_started, upload_started),
        _step("upload", upload_started, done),
    ]
    return Published(record_uri, record, record_bytes, steps)


def publish_status(published: Published) -> str:
    """콜백 `status_msg` (LINEAGE_INFO)."""
    record = published.record
    return json.dumps(
        {
            "outputs": [
                {
                    "uri": published.record_uri,
                    "name": _RECORD,
                    "bytes": len(published.record_bytes),
                    "sha256": digest_of(published.record_bytes),
                    "role": "primary",
                }
            ],
            "inputs": [
                {"uri": record["pack_uri"], "bytes": record["bytes"], "sha256": record["sha256"]}
            ],
            "steps": published.steps,
        },
        ensure_ascii=False,
    )


def _step(name: str, started: datetime, ended: datetime) -> dict[str, Any]:
    return {
        "name": name,
        "tool": "ftplib",
        "started_at": started.isoformat(timespec="seconds"),
        "ended_at": ended.isoformat(timespec="seconds"),
    }


__all__ = ["ConnectionSource", "PublishFailed", "Published", "publish", "publish_status"]
```

- [ ] **Step 5: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests/unit`
Expected: 전부 PASS (새 테스트 12건 포함)

- [ ] **Step 6: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/publish.py backend/ardp-packager/tests/unit/packager_rows.py backend/ardp-packager/tests/unit/test_publish.py
git commit   # 예: "feat : 패키저 발행 순서 조립 추가"
```

---

### Task 5: 서비스의 발행 경로 교체

**Files:**
- Modify: `backend/ardp-packager/src/service.py`
- Modify: `backend/ardp-packager/tests/unit/test_service_surface.py`

**Interfaces:**
- Consumes: Task 4 `publish` · `publish_status` · `PublishFailed`, `FakeSource` · `FakeFtp`
- Produces: `service._publish(store, source, request)` (세 번째 인자 `source` 추가), 모듈 속성 `service._connect`(테스트가 `FakeFtp` 로 바꾼다)

- [ ] **Step 1: 실패하는 테스트 작성**

`backend/ardp-packager/tests/unit/test_service_surface.py` 에서 `test_publishing_leaves_a_pointer_to_the_tarball` 를 삭제하고 아래 두 테스트를 추가한다. import 에 `FakeFtp` 를 더한다(`from packager_rows import FakeFtp, FakeSource, chain, store_for`).

```python
PACK = OUTPUT + "81_7c1e9a02-0000-4000-8000-000000000000.tar.gz"
PUBLISH_OUT = "s3://ardp/job/81/7/bbbbbbbb-0000-4000-8000-000000000000/"


def _publishing(monkeypatch, ftp: FakeFtp) -> tuple[list[tuple[str, dict]], object]:
    store = store_for([])
    store.put(PACK, b"pack")
    source = FakeSource([], connections={12: ("ftp", {"host": "h", "base_path": "/in", "username": "u"}, "pw")})
    sent = _capture(monkeypatch)
    monkeypatch.setattr(service, "_connect", ftp)
    r = _execute(
        _client(store, source),
        "/publishing/execute",
        input_uri=PACK,
        output_uri=PUBLISH_OUT,
        parameters={"job_connection_id": 12},
    )
    assert r.status_code == 202
    return sent, store


def test_publishing_delivers_and_calls_back(monkeypatch) -> None:
    ftp = FakeFtp()
    sent, store = _publishing(monkeypatch, ftp)

    ((_, body),) = sent
    assert body["status"] == "COMPLETED"
    assert body["output_uri"] == PUBLISH_OUT + "published.json"
    assert json.loads(store.objects[body["output_uri"]])["destination"].startswith("ftp://h:21/in/")
    assert set(ftp.files) == {
        "81_7c1e9a02-0000-4000-8000-000000000000.tar.gz",
        "81_7c1e9a02-0000-4000-8000-000000000000.tar.gz.sha256",
    }


def test_publishing_failure_is_reported(monkeypatch) -> None:
    from ardp_packager.ftp import DeliveryError

    sent, _ = _publishing(monkeypatch, FakeFtp(fail=DeliveryError("목적지 접속 실패: ftp://h:21/in")))

    ((_, body),) = sent
    assert body["status"] == "FAILED" and body["output_uri"] is None
    assert body["status_msg"] == "목적지 접속 실패: ftp://h:21/in"
```

- [ ] **Step 2: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_service_surface.py`
Expected: FAIL — `AttributeError: <module 'ardp_packager.service'> has no attribute '_connect'`

- [ ] **Step 3: 구현**

`backend/ardp-packager/src/service.py` 에서:

import 에 추가한다.

```python
from .ftp import FtpUploader
from .publish import PublishFailed, publish, publish_status
```

`_running_lock = threading.Lock()` 아래에 추가한다.

```python
#: 목적지 전송 구현. 테스트에서 Fake 로 교체한다.
_connect = FtpUploader
```

`publishing` 라우트의 `tasks.add_task(_publish, store, request)` 를 `tasks.add_task(_publish, store, rows, request)` 로 바꾸고, docstring 을 아래로 바꾼다.

```python
        """봉인된 tar.gz 를 목적지 FTP 로 보냅니다.

        `parameters.job_connection_id` 가 가리키는 목적지 복사본으로 접속합니다. 같은 이름의 파일이
        있으면 덮어씁니다. 결과는 `callback_url` 로 한 번 보냅니다.
        """
```

`_publish` 함수 전체를 아래로 바꾼다.

```python
def _publish(store: Storage, source: Any, request: ExecuteIn) -> None:
    """tar.gz 와 `.sha256` 을 목적지로 보낸다 (발행 설계서 §4)."""
    try:
        published = publish(
            request.input_uri,
            request.output_uri,
            request.parameters,
            source,
            store,
            connect=_connect,
        )
    except PublishFailed as exc:
        log.warning("발행 실패 %s: %s", request.input_uri, exc)
        _callback(request.callback_url, _failed(str(exc)))
        return
    except Exception as exc:  # noqa: BLE001  어떤 오류든 실패 콜백으로 알린다
        log.exception("발행 실패 %s", request.input_uri)
        _callback(request.callback_url, _failed(f"발행 실패: {type(exc).__name__}: {exc}"))
        return
    log.info("발행 %s → %s", request.input_uri, published.record["destination"])
    _callback(
        request.callback_url,
        {
            "status": "COMPLETED",
            "status_msg": publish_status(published),
            "output_uri": published.record_uri,
            "component_version": VERSION,
        },
    )
```

모듈 docstring 의 `POST /publishing/execute   202 → 팩 포인터를 남기고 callback_url 로 결과 전송` 을 `POST /publishing/execute   202 → 목적지 FTP 로 전송 후 callback_url 로 결과 전송` 으로 바꾼다.

- [ ] **Step 4: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests`
Expected: 전부 PASS (통합은 환경에 따라 SKIP)

- [ ] **Step 5: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/service.py backend/ardp-packager/tests/unit/test_service_surface.py
git commit   # 예: "feat : 패키저 발행을 목적지 FTP 전송으로 교체"
```

---

### Task 6: 계약 · 테스트 문서 갱신

**Files:**
- Modify: `contracts/interface.md`, `contracts/component-surface.md`, `backend/ardp-app-orchestrator/docs/schema.md`, `docs/superpowers/specs/2026-10-13-packager-bundling-design.md`

**Interfaces:** 없음 (문서만)

- [ ] **Step 1: interface.md**

OR-IF-008 · OR-IF-009 절의 문장

```
패키저의 publishing 은 같은 목적지에 같은 이름의 팩을 **덮어써야** 복원이 성립한다 — 그것은
패키저의 계약이지 오케스트레이터가 확인하는 것이 아니다. **미정: 패키저 쪽 명세.**
```

를 아래로 바꾼다.

```
패키저의 publishing 은 같은 목적지에 같은 이름의 팩을 **덮어써야** 복원이 성립한다. 그것은
패키저의 계약이지 오케스트레이터가 확인하는 것이 아니다. 패키저는 목적지 FTP 의 `base_path` 밑에
기존 `.sha256` 과 tar.gz 를 지운 뒤 `{job_id}_{run_id}.tar.gz` 를 정식 이름으로 올리고 크기를 확인한 다음
`.sha256` 을 마지막에 올린다. 수신 측은 `.sha256` 이 있을 때만 완성으로 본다 (2026-10-14, `docs/superpowers/specs/2026-10-13-packager-publishing-design.md` §2).
```

CN-IF-002 절의 `` `input_uri` 는 `bundling` 이 실제로 쓴 번들 파일이다. **`publishing` 은 미구현이다.** `` 를 `` `input_uri` 는 `bundling` 이 실제로 쓴 tar.gz 다. `` 로 바꾼다.

- [ ] **Step 2: component-surface.md · schema.md**

`contracts/component-surface.md` §6 의 패키저 예외 문장에서 `` `orc_run_edge` 를 읽기 전용으로 직접 조회한다 `` 를 `` `orc_run_edge` 를, 발행할 때는 `orc_job_connection` 을 읽기 전용으로 직접 조회한다 `` 로 바꾼다.

`backend/ardp-app-orchestrator/docs/schema.md` 의 패키저 행 끝(`` `orc_run_edge(parent_run_id, child_run_id, child_attempt_seq)` ``) 뒤에 `` · `orc_job_connection(job_connection_id, connection_type, config, secret)` `` 를 붙인다.

- [ ] **Step 3: .env.test 주석**

`backend/ardp-packager/.env.test` 주석의 실행 명령에 `--with pyftpdlib` 를 더하고, FTP 테스트는 테스트 안에서 `pyftpdlib` 서버를 띄우며 없으면 skip 이라는 한 줄을 추가한다.

- [ ] **Step 4: 봉인 설계서 §7**

`docs/superpowers/specs/2026-10-13-packager-bundling-design.md` §7 끝에 한 줄을 추가한다.

```
이 임시 조정은 [발행 설계서](2026-10-13-packager-publishing-design.md)로 대체되었다.
```

- [ ] **Step 5: 확인**

Run: `uv run pytest tests/architecture -q` (루트)
Expected: 46 passed, 6 skipped (변경 전과 같음)

- [ ] **Step 6: 커밋 지점 (사용자 요청 시)**

```bash
git add contracts/interface.md contracts/component-surface.md backend/ardp-app-orchestrator/docs/schema.md backend/ardp-packager/.env.test docs/superpowers/specs/2026-10-13-packager-bundling-design.md
git commit   # 예: "docs : 패키저 발행 덮어쓰기 계약 반영"
```

---

### Task 7: 전체 검증

**Files:** 없음

- [ ] **Step 1: 린트 · 형식**

Run: `uv run ruff check backend/ardp-packager` 와 `uv run ruff format --check backend/ardp-packager`
Expected: 오류 없음. 형식 차이는 `uv run ruff format backend/ardp-packager` 로 고친다.

- [ ] **Step 2: 단위**

Run: `PYTEST backend/ardp-packager/tests/unit`
Expected: 전부 PASS

- [ ] **Step 3: 로컬 통합 (DB · S3 · FTP)**

테스트 DB 와 SeaweedFS 를 띄운다(`backend/ardp-packager/.env.test` 주석).

Run: `PYTEST_FTP backend/ardp-packager/tests/integration`
Expected: DB 6 + S3 3 + FTP 8 = 17건 PASS, SKIP 0건

- [ ] **Step 4: 아키텍처**

Run: `uv run pytest tests/architecture -q`
Expected: 46 passed, 6 skipped

- [ ] **Step 5: 개발서버 확인 (사용자와 함께, 배포 승인 후)**

1. 패키저 이미지를 다시 빌드해 기동하고 `python -m src doctor` 가 모두 `ok` 인지 본다(`orc_job_connection` 컬럼 포함).
2. 목적지가 FTP 인 Job 하나를 끝까지 실행한다. publishing run 이 `COMPLETED` 인지 본다.
3. 목적지 FTP 의 `base_path` 에서 두 파일을 받아 `sha256sum -c {name}.tar.gz.sha256` 이 `OK` 인지 본다.
4. 같은 Job 을 `POST /jobs/{id}/publish`(OR-IF-009)로 다시 발행해 파일이 덮어써지는지 본다.

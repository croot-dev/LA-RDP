# ardp-packager 봉인(bundling) 재구성 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 패키저가 오케스트레이터 DB 에서 대상 run 을 읽고, semantic 까지 성공한 문서의 파일을 S3 에서 스트리밍으로 읽어 tar.gz 하나와 메타 파일 3개로 봉인한다.

**Architecture:** 순수 로직(`contents.py`: 분류 · 선택 · lineage 한 줄)과 입출력(`db.py`: psycopg 서버 측 커서, `storage.py`: S3, `archive.py`: tar.gz → 멀티파트 업로드)을 나누고, `pack.py` 가 봉인 순서를 조립한다. `service.py` 는 HTTP 표면과 콜백 전송만 맡는다. 기존 팩 코드(`assemble.py` · `bundle.py` · `codec.py` · `contract.py`)는 삭제한다.

**Tech Stack:** Python 3.11, FastAPI, psycopg 3(`psycopg[binary]`), boto3, httpx, pydantic-settings, 표준 `tarfile`(스트림 모드 `w|gz`), pytest.

**Spec:** `docs/superpowers/specs/2026-10-13-packager-bundling-design.md`

## Global Constraints

- 설정은 루트 `.env` 를 `pydantic-settings` 로만 읽는다. `os.environ` · `os.getenv` 금지 (루트 CLAUDE.md 규칙 1).
- 컴포넌트 안의 import 는 상대경로다. `import src…` 금지. 형제 컴포넌트 import 금지 (test_06).
- 제품 코드에서 `__file__` 로 부모 폴더를 거슬러 올라가는 경로 계산 금지 (test_08). 테스트는 예외다.
- DB 접속 키는 `ARDP_PG_DSN`(이미 `.env.example` 에 있음). `ARDP_ORCHESTRATOR_CALLBACK_URL` 은 패키저가 더 이상 읽지 않는다.
- 패키저는 `ardp.orc_job` · `orc_run` · `orc_component_module` · `orc_component` · `orc_run_edge` 를 읽기만 한다. 쓰기 금지.
- 팩 이름은 `{job_id}_{run_id}`. tar 안 순서는 `data/…` → `metadata/lineage.jsonl` → `manifest.json` → `checksums.txt`.
- `manifest.files[]` 필드는 `path` · `role` · `component` · `run_id` · `bytes` · `sha256`(접두사 `sha256:`). `is_canonical` · `spec_version` · qa 는 넣지 않는다.
- `checksums.txt` 는 `sha256sum -c` 형식(해시 64자, 공백 2칸, 경로). 자기 자신은 담지 않는다.
- 콜백 재시도는 연결 오류와 5xx 만, 최대 3회. 4xx 는 바로 중단.
- `VERSION = "0.2.0"`.
- 주석 · docstring 은 한국 개발자 향 문체: `«»` `「」` 금지, 줄표(`—`) 지양, 서술어로 끝나는 문장, 1~3줄. 구현 주석은 `~한다`, 라우트 docstring 은 `~합니다`.
- 커밋은 사용자가 요청할 때만 한다. 커밋 메시지는 `commit-style` 스킬을 따르고 `Co-Authored-By` 꼬리말을 넣지 않는다. `main` 에 직접 커밋하지 않는다(브랜치 `docs/packager-bundling-design`).

## Review Focus

- 성공한 run 인데 S3 폴더가 비어 있다 → 빈 팩을 만들지 말고 업로드를 취소한 뒤 실패해야 한다 (Task 5 `test_completed_run_with_empty_folder_fails_and_aborts`).
- 파일 이름에 한글 · 공백이 있다(`구성명세.json`, `원본 파일.pdf`) → tar 안 경로와 해시가 그대로 보존되어야 한다 (Task 2 `test_stream_lands_in_order_with_matching_hashes`).
- `status_msg` 가 JSON 이 아니거나 JSON 배열이다 → role · method_refs 는 비고 봉인은 계속되어야 한다 (Task 3 `test_non_json_status_msg_is_ignored`).
- 오케스트레이터 콜백 주소에 끝까지 닿지 않는다 → 3회 시도 후 로그만 남기고 백그라운드 작업이 예외로 죽지 않아야 한다 (Task 6 `test_callback_gives_up_quietly_when_unreachable`).
- 파일 하나가 업로드 조각 경계를 여러 번 넘는다 → 조각을 이어 붙인 결과의 해시가 원본과 같아야 한다 (Task 2 `part_size=1024` 로 5000바이트 파일).

---

## File Structure

| 파일 | 변경 | 책임 |
|---|---|---|
| `backend/ardp-packager/src/storage.py` | 수정 | S3 · 메모리 저장소. 목록 · 스트림 읽기 · 쓰기 · 멀티파트 |
| `backend/ardp-packager/src/archive.py` | 신규 | 멀티파트 업로드 쓰기 객체, tar.gz 스트리밍과 sha256 |
| `backend/ardp-packager/src/contents.py` | 신규 | `RunRow`, run 분류, 문서 선택, `lineage.jsonl` 한 줄 |
| `backend/ardp-packager/src/db.py` | 신규 | 오케스트레이터 DB 조회(서버 측 커서), 컬럼 검사 |
| `backend/ardp-packager/src/pack.py` | 신규 | `Target`, 봉인 순서, manifest · checksums, 콜백 `status_msg` |
| `backend/ardp-packager/src/service.py` | 수정 | 라우트 3개, 백그라운드 실행, 콜백 재시도 |
| `backend/ardp-packager/src/settings.py` | 수정 | `pg_dsn` 추가, `orchestrator_callback_url` 제거 |
| `backend/ardp-packager/src/__main__.py` | 수정 | `doctor` · `demo` 재작성 |
| `backend/ardp-packager/src/assemble.py` · `bundle.py` · `codec.py` · `contract.py` | 삭제 | 기존 팩 형식 |
| `backend/ardp-packager/pyproject.toml` | 수정 | `psycopg[binary]` 추가 |
| `backend/ardp-packager/.env.test` | 신규 | 로컬 통합 테스트용 DB · S3 주소와 실행 방법(주석) |
| `backend/ardp-packager/tests/unit/packager_rows.py` | 신규 | 테스트용 `row` · `chain` · `FakeSource` · `store_for` |
| `backend/ardp-packager/tests/unit/test_storage.py` · `test_archive.py` · `test_contents.py` · `test_pack.py` · `test_settings.py` · `test_console_commands.py` | 신규 | 단위 테스트 |
| `backend/ardp-packager/tests/unit/test_service_surface.py` | 수정 | 새 서비스 API |
| `backend/ardp-packager/tests/unit/test_assemble_from_lineage.py` | 삭제 | 기존 형식 |
| `backend/ardp-packager/tests/integration/conftest.py` · `test_db_query.py` · `test_s3_multipart.py` | 신규 | 로컬 통합 테스트(없으면 skip) |
| `contracts/component-surface.md` · `contracts/interface.md` · `backend/ardp-app-orchestrator/docs/schema.md` · `.env.example` · `docker-compose.yml` · `build/Dockerfile.packager` · `Makefile` | 수정 | 문서 · 주석 |

테스트 명령은 루트에서 `make test-packager` 이다. 파일 하나만 돌릴 때는 아래 형식을 쓴다.

```bash
UV_PROJECT_ENVIRONMENT="backend/ardp-packager/.venv" \
  uv run --package ardp-packager --with pytest pytest backend/ardp-packager/tests/unit/test_storage.py -q
```

이하 각 Task 에서 `PYTEST <경로>` 는 위 명령에서 경로만 바꾼 것을 뜻한다.

---

### Task 1: 저장소에 스트림 읽기 · 멀티파트 · 메모리 구현 추가

**Files:**
- Modify: `backend/ardp-packager/src/storage.py`
- Test: `backend/ardp-packager/tests/unit/test_storage.py`

**Interfaces:**
- Consumes: 없음
- Produces:
  - `Obj(uri: str, name: str, size: int)`
  - `Storage` 프로토콜: `list(prefix) -> list[Obj]`, `open(uri) -> BinaryIO`, `put(uri, data: bytes) -> None`, `upload(uri, fp: BinaryIO) -> None`, `start_multipart(uri) -> str`, `upload_part(uri, upload_id, number: int, data: bytes) -> str`, `complete_multipart(uri, upload_id, etags: list[str]) -> None`, `abort_multipart(uri, upload_id) -> None`
  - `S3Storage(endpoint=, access_key=, secret_key=, region=)` (위 프로토콜 구현, 기존 `get` 은 Task 6 에서 제거)
  - `MemoryStorage()` — 속성 `objects: dict[str, bytes]`, `aborted: list[str]`, `open_uploads: int`

- [ ] **Step 1: 실패하는 테스트 작성**

`backend/ardp-packager/tests/unit/test_storage.py`:

```python
"""메모리 저장소가 S3 와 같은 규칙으로 동작하는지 확인한다."""

from __future__ import annotations

from ardp_packager.storage import MemoryStorage


def test_memory_storage_lists_only_files_under_the_prefix() -> None:
    store = MemoryStorage()
    store.put("s3://ardp/a/x.json", b"1")
    store.put("s3://ardp/a/sub/y.json", b"22")
    store.put("s3://ardp/b/z.json", b"3")

    found = [(o.name, o.size) for o in store.list("s3://ardp/a/")]

    assert found == [("sub/y.json", 2), ("x.json", 1)]


def test_memory_storage_opens_a_readable_stream() -> None:
    store = MemoryStorage()
    store.put("s3://ardp/a/x.bin", b"abc")

    with store.open("s3://ardp/a/x.bin") as body:
        assert body.read(2) == b"ab"
        assert body.read() == b"c"


def test_memory_multipart_joins_parts_in_order_on_complete() -> None:
    store = MemoryStorage()
    uri = "s3://ardp/t.bin"
    upload_id = store.start_multipart(uri)
    first = store.upload_part(uri, upload_id, 1, b"A")
    second = store.upload_part(uri, upload_id, 2, b"B")

    store.complete_multipart(uri, upload_id, [first, second])

    assert store.objects[uri] == b"AB"
    assert store.open_uploads == 0


def test_memory_abort_leaves_no_object() -> None:
    store = MemoryStorage()
    uri = "s3://ardp/t.bin"
    upload_id = store.start_multipart(uri)
    store.upload_part(uri, upload_id, 1, b"A")

    store.abort_multipart(uri, upload_id)

    assert uri not in store.objects
    assert store.open_uploads == 0
    assert store.aborted == [uri]
```

- [ ] **Step 2: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_storage.py`
Expected: FAIL — `ImportError: cannot import name 'MemoryStorage'`

- [ ] **Step 3: 구현**

`backend/ardp-packager/src/storage.py` 전체를 아래로 바꾼다. 기존 `get` 은 `assemble.py` · `service.py` 가 아직 쓰므로 Task 6 까지 남긴다.

```python
"""오브젝트 스토리지 — `s3://bucket/key` 읽기 · 쓰기 · 멀티파트 업로드.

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
    def put(self, uri: str, data: bytes) -> None: ...
    def upload(self, uri: str, fp: BinaryIO) -> None: ...
    def start_multipart(self, uri: str) -> str: ...
    def upload_part(self, uri: str, upload_id: str, number: int, data: bytes) -> str: ...
    def complete_multipart(self, uri: str, upload_id: str, etags: list[str]) -> None: ...
    def abort_multipart(self, uri: str, upload_id: str) -> None: ...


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

    def get(self, uri: str) -> bytes:
        bucket, key = split(uri)
        return self._client.get_object(Bucket=bucket, Key=key)["Body"].read()

    def open(self, uri: str) -> BinaryIO:
        bucket, key = split(uri)
        return self._client.get_object(Bucket=bucket, Key=key)["Body"]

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


__all__ = ["MemoryStorage", "Obj", "S3Storage", "Storage", "split"]
```

- [ ] **Step 4: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests`
Expected: 새 테스트 4건 PASS, 기존 테스트 5건도 PASS

- [ ] **Step 5: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/storage.py backend/ardp-packager/tests/unit/test_storage.py
git commit   # commit-style 스킬로 메시지 작성. 예: "feat : 패키저 저장소 멀티파트 업로드 추가"
```

---

### Task 2: tar.gz 스트리밍과 멀티파트 업로드 쓰기 객체

**Files:**
- Create: `backend/ardp-packager/src/archive.py`
- Test: `backend/ardp-packager/tests/unit/test_archive.py`

**Interfaces:**
- Consumes: Task 1 의 `Storage` · `MemoryStorage`
- Produces:
  - `PART_SIZE: int = 64 * 1024 * 1024`
  - `digest_of(data: bytes) -> str` (`"sha256:" + hex`)
  - `SizeMismatch(RuntimeError)`
  - `MultipartUpload(storage, uri, *, part_size=PART_SIZE)` — `write(data) -> int`, `complete() -> str`(업로드한 전체 바이트의 `sha256:…`), `abort() -> None`, 속성 `uri: str`, `bytes: int`
  - `TarWriter(upload, root: str, *, mtime: float | None = None)` — `add_stream(path, size, stream) -> str`, `add_bytes(path, data) -> str`, `close() -> None`. 반환값은 그 파일의 `sha256:…`. tar 안 이름은 `{root}/{path}`

- [ ] **Step 1: 실패하는 테스트 작성**

`backend/ardp-packager/tests/unit/test_archive.py`:

```python
"""tar.gz 를 스트리밍으로 만들어 조각 업로드하는 동작을 확인한다."""

from __future__ import annotations

import hashlib
import io
import os
import tarfile

import pytest
from ardp_packager.archive import MultipartUpload, SizeMismatch, TarWriter, digest_of
from ardp_packager.storage import MemoryStorage

URI = "s3://ardp/job/81/7/run/pack.tar.gz"


def _untar(blob: bytes) -> list[tuple[str, bytes]]:
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        return [(m.name, tar.extractfile(m).read()) for m in tar.getmembers()]


def test_stream_lands_in_order_with_matching_hashes() -> None:
    store = MemoryStorage()
    upload = MultipartUpload(store, URI, part_size=1024)
    tar = TarWriter(upload, "81_run", mtime=0)
    big = os.urandom(5000)  # 조각(1024바이트) 경계를 여러 번 넘는다

    first = tar.add_stream("data/raw/r1/원본 파일.pdf", len(big), io.BytesIO(big))
    second = tar.add_bytes("manifest.json", b"{}")
    tar.close()
    whole = upload.complete()

    blob = store.objects[URI]
    assert _untar(blob) == [("81_run/data/raw/r1/원본 파일.pdf", big), ("81_run/manifest.json", b"{}")]
    assert first == digest_of(big)
    assert second == "sha256:" + hashlib.sha256(b"{}").hexdigest()
    assert whole == digest_of(blob)
    assert upload.bytes == len(blob)


def test_short_stream_is_a_size_mismatch() -> None:
    tar = TarWriter(MultipartUpload(MemoryStorage(), URI, part_size=1024), "r", mtime=0)

    with pytest.raises(SizeMismatch):
        tar.add_stream("a.bin", 10, io.BytesIO(b"123"))


def test_long_stream_is_a_size_mismatch() -> None:
    tar = TarWriter(MultipartUpload(MemoryStorage(), URI, part_size=1024), "r", mtime=0)

    with pytest.raises(SizeMismatch):
        tar.add_stream("a.bin", 3, io.BytesIO(b"123456"))


def test_abort_discards_the_upload() -> None:
    store = MemoryStorage()
    upload = MultipartUpload(store, URI, part_size=1024)
    upload.write(os.urandom(3000))

    upload.abort()

    assert URI not in store.objects
    assert store.open_uploads == 0
    assert store.aborted == [URI]
```

- [ ] **Step 2: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_archive.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'ardp_packager.archive'`

- [ ] **Step 3: 구현**

`backend/ardp-packager/src/archive.py`:

```python
"""tar.gz 스트리밍. S3 에서 읽은 바이트를 압축해 멀티파트 업로드로 바로 올린다.

메모리에는 업로드 조각 하나 정도만 둔다. 설계서 §4.1 참고.
"""

from __future__ import annotations

import hashlib
import io
import tarfile
import time
from typing import BinaryIO

from .storage import Storage

#: S3 멀티파트 업로드 조각 크기. 마지막 조각을 빼면 5MB 이상이어야 한다.
PART_SIZE = 64 * 1024 * 1024


def digest_of(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


class SizeMismatch(RuntimeError):
    """S3 목록의 크기와 실제로 읽은 크기가 다르다."""


class MultipartUpload(io.RawIOBase):
    """쓰는 바이트를 조각 단위로 멀티파트 업로드하는 쓰기 객체."""

    def __init__(self, storage: Storage, uri: str, *, part_size: int = PART_SIZE) -> None:
        super().__init__()
        self.uri = uri
        self.bytes = 0
        self._storage = storage
        self._part_size = part_size
        self._buffer = bytearray()
        self._etags: list[str] = []
        self._hash = hashlib.sha256()
        self._upload_id = storage.start_multipart(uri)

    def writable(self) -> bool:
        return True

    def write(self, data) -> int:  # type: ignore[override]
        chunk = bytes(data)
        self._buffer += chunk
        self._hash.update(chunk)
        self.bytes += len(chunk)
        while len(self._buffer) >= self._part_size:
            self._send(bytes(self._buffer[: self._part_size]))
            del self._buffer[: self._part_size]
        return len(chunk)

    def complete(self) -> str:
        """남은 버퍼를 올리고 업로드를 완료한다. 업로드한 전체 바이트의 해시를 돌려준다."""
        if self._buffer or not self._etags:
            self._send(bytes(self._buffer))
            self._buffer.clear()
        self._storage.complete_multipart(self.uri, self._upload_id, self._etags)
        return "sha256:" + self._hash.hexdigest()

    def abort(self) -> None:
        self._storage.abort_multipart(self.uri, self._upload_id)

    def _send(self, part: bytes) -> None:
        number = len(self._etags) + 1
        self._etags.append(self._storage.upload_part(self.uri, self._upload_id, number, part))


class _Hashing:
    """읽은 바이트의 sha256 과 바이트 수를 함께 센다."""

    def __init__(self, stream: BinaryIO) -> None:
        self._stream = stream
        self._hash = hashlib.sha256()
        self.bytes = 0

    def read(self, size: int = -1) -> bytes:
        data = self._stream.read(size)
        self._hash.update(data)
        self.bytes += len(data)
        return data

    @property
    def digest(self) -> str:
        return "sha256:" + self._hash.hexdigest()


class TarWriter:
    """`{root}/{path}` 이름으로 파일을 차례로 tar.gz 에 추가한다."""

    def __init__(self, upload: MultipartUpload, root: str, *, mtime: float | None = None) -> None:
        self._tar = tarfile.open(fileobj=upload, mode="w|gz")
        self._root = root
        self._mtime = int(time.time() if mtime is None else mtime)

    def add_stream(self, path: str, size: int, stream: BinaryIO) -> str:
        info = tarfile.TarInfo(f"{self._root}/{path}")
        info.size, info.mtime, info.mode = size, self._mtime, 0o644
        reader = _Hashing(stream)
        try:
            self._tar.addfile(info, reader)
        except OSError as exc:
            # tarfile 은 스트림이 size 보다 짧으면 OSError 를 낸다. 네트워크 오류는 그대로 올린다.
            if reader.bytes < size:
                raise SizeMismatch(f"{path}: 목록 크기 {size}, 읽은 크기 {reader.bytes}") from exc
            raise
        if stream.read(1):
            raise SizeMismatch(f"{path}: 목록 크기 {size} 보다 길다")
        return reader.digest

    def add_bytes(self, path: str, data: bytes) -> str:
        return self.add_stream(path, len(data), io.BytesIO(data))

    def close(self) -> None:
        self._tar.close()


__all__ = ["PART_SIZE", "MultipartUpload", "SizeMismatch", "TarWriter", "digest_of"]
```

- [ ] **Step 4: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_archive.py`
Expected: 4건 PASS

- [ ] **Step 5: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/archive.py backend/ardp-packager/tests/unit/test_archive.py
git commit   # 예: "feat : 패키저 tar.gz 스트리밍 업로드 추가"
```

---

### Task 3: run 분류 · 문서 선택 · lineage 한 줄

**Files:**
- Create: `backend/ardp-packager/src/contents.py`
- Create: `backend/ardp-packager/tests/unit/packager_rows.py`
- Test: `backend/ardp-packager/tests/unit/test_contents.py`

**Interfaces:**
- Consumes: 없음
- Produces:
  - 상수 `COMPLETED = "COMPLETED"`, `RAW = "raw"`, `EXTRACT = "extract"`, `SEMANTIC = "semantic"`, `FOLDERS: dict[tuple[str, str], str]`
  - `RunRow(run_id, component_nm, module_nm, status, attempt_seq, input_uri, output_uri, component_version, status_msg, requested_at, completed_at, parent_run_ids: tuple[str, ...])` (frozen dataclass)
  - `lineage_info(status_msg: str | None) -> dict | None`
  - `Indexed(run_id, component, folder: str | None, status, output_uri, parents: tuple[str, ...], roles: dict[str, str | None])`
  - `index_entry(run: RunRow) -> Indexed`
  - `Document(raw: Indexed, extract: Indexed, semantic: Indexed)` + 속성 `runs -> tuple[Indexed, Indexed, Indexed]`
  - `select_documents(entries: Iterable[Indexed]) -> list[Document]` (루트 run_id 순)
  - `lineage_record(run: RunRow, job_id: int) -> dict` (`packaged` 는 없다. Task 5 가 채운다)
  - 테스트 도우미 `packager_rows.py`: `T0`, `row(...)`, `chain(n, *, extract_status=, semantic_status=, job=81)`, `FakeSource(rows, title=)`, `store_for(rows) -> MemoryStorage`

- [ ] **Step 1: 테스트 도우미 작성**

`backend/ardp-packager/tests/unit/packager_rows.py`:

```python
"""단위 테스트가 함께 쓰는 샘플 run 과 Fake 저장소 · 조회 객체."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

from ardp_packager.contents import RunRow
from ardp_packager.storage import MemoryStorage

T0 = datetime(2026, 10, 13, 1, 0, tzinfo=UTC)


def row(
    run_id: str,
    component_nm: str,
    module_nm: str,
    *,
    status: str = "COMPLETED",
    parents: tuple[str, ...] = (),
    output_uri: str | None = None,
    status_msg: str | None = None,
    attempt_seq: int = 1,
    input_uri: str | None = None,
    version: str | None = "0.1.0",
) -> RunRow:
    return RunRow(
        run_id=run_id,
        component_nm=component_nm,
        module_nm=module_nm,
        status=status,
        attempt_seq=attempt_seq,
        input_uri=input_uri or f"/upload/{run_id}.pdf",
        output_uri=output_uri,
        component_version=version,
        status_msg=status_msg,
        requested_at=T0,
        completed_at=T0,
        parent_run_ids=tuple(parents),
    )


def chain(
    n: int, *, extract_status: str = "COMPLETED", semantic_status: str = "COMPLETED", job: int = 81
) -> list[RunRow]:
    """문서 하나의 run 3개. 커넥터 → extractor → semantic 순서로 엣지이 있다."""
    base = f"s3://ardp/job/{job}"
    raw = row(f"raw-{n}", "ardp-connector", "main", output_uri=f"{base}/1/raw-{n}/doc{n}.pdf")
    ext = row(
        f"ext-{n}",
        "ardp-extractor",
        "main",
        status=extract_status,
        parents=(raw.run_id,),
        output_uri=f"{base}/2/ext-{n}/document.json",
    )
    sem = row(
        f"sem-{n}",
        "ardp-domain-agent",
        "semantic_analysis",
        status=semantic_status,
        parents=(ext.run_id,),
        output_uri=f"{base}/3/sem-{n}/items.jsonl",
    )
    return [raw, ext, sem]


class FakeSource:
    def __init__(self, rows: list[RunRow], title: str = "2026 보고서") -> None:
        self.rows = rows
        self.title = title

    def job_title(self, job_id: int) -> str:
        return self.title

    def runs(self, job_id: int) -> Iterator[RunRow]:
        yield from self.rows


def store_for(rows: list[RunRow]) -> MemoryStorage:
    """run 마다 output_uri 파일을 놓는다. extractor 폴더에는 `구성명세.json` 을 더 놓는다."""
    store = MemoryStorage()
    for r in rows:
        if not r.output_uri:
            continue
        store.put(r.output_uri, f"{r.run_id} 본문".encode())
        if r.component_nm == "ardp-extractor":
            store.put(r.output_uri.rsplit("/", 1)[0] + "/구성명세.json", b"{}")
    return store
```

- [ ] **Step 2: 실패하는 테스트 작성**

`backend/ardp-packager/tests/unit/test_contents.py`:

```python
"""run 분류 · 문서 선택 · lineage 한 줄을 확인한다."""

from __future__ import annotations

import json

from ardp_packager.contents import index_entry, lineage_record, select_documents
from packager_rows import T0, chain, row


def _docs(rows):
    return select_documents(index_entry(r) for r in rows)


def test_a_document_needs_all_three_runs_completed() -> None:
    rows = chain(1) + chain(2, extract_status="FAILED") + chain(3, semantic_status="FAILED")

    assert [d.raw.run_id for d in _docs(rows)] == ["raw-1"]


def test_relation_failure_does_not_drop_a_document() -> None:
    relation = row(
        "rel-1", "ardp-domain-agent", "relation_extraction", status="FAILED", parents=("sem-1",)
    )

    docs = _docs(chain(1) + [relation])

    assert [(d.raw.run_id, d.extract.run_id, d.semantic.run_id) for d in docs] == [
        ("raw-1", "ext-1", "sem-1")
    ]


def test_runs_outside_the_three_folders_are_not_classified() -> None:
    assert index_entry(row("bnd", "ardp-packager", "bundling")).folder is None
    assert index_entry(row("rel", "ardp-domain-agent", "relation_extraction")).folder is None


def test_a_raw_run_without_children_is_not_a_document() -> None:
    alone = row("raw-9", "ardp-connector", "main", output_uri="s3://ardp/job/81/1/raw-9/a.pdf")

    assert _docs([alone]) == []


def test_roles_come_from_the_callback_outputs() -> None:
    info = json.dumps(
        {"outputs": [{"name": "document.json", "role": "primary"}, {"name": "blocks.jsonl"}]}
    )

    entry = index_entry(row("ext-1", "ardp-extractor", "main", status_msg=info))

    assert entry.roles == {"document.json": "primary", "blocks.jsonl": None}


def test_non_json_status_msg_is_ignored() -> None:
    for msg in ("추출 실패", "[1, 2]", ""):
        entry = index_entry(row("ext-1", "ardp-extractor", "main", status_msg=msg))
        record = lineage_record(row("ext-1", "ardp-extractor", "main", status_msg=msg), 81)

        assert entry.roles == {}
        assert record["method_refs"] == []
        assert record["input_refs"] == [{"uri": "/upload/ext-1.pdf"}]


def test_lineage_record_fields() -> None:
    info = json.dumps(
        {
            "inputs": [{"uri": "s3://in/a.pdf"}],
            "outputs": [{"uri": "s3://out/document.json", "name": "document.json"}],
            "steps": [{"name": "parse", "tool": "x"}],
            "stub": True,
        }
    )
    run = row(
        "ext-1",
        "ardp-extractor",
        "main",
        parents=("raw-1",),
        status_msg=info,
        output_uri="s3://out/document.json",
    )

    assert lineage_record(run, 81) == {
        "run_id": "ext-1",
        "job_id": 81,
        "component": "ardp-extractor",
        "module": "main",
        "status": "COMPLETED",
        "attempt": 1,
        "version": "0.1.0",
        "input_refs": [{"uri": "s3://in/a.pdf"}],
        "output_refs": [{"uri": "s3://out/document.json", "name": "document.json"}],
        "method_refs": [{"name": "parse", "tool": "x"}],
        "depends_on_run_ids": ["raw-1"],
        "started_at": T0.isoformat(timespec="seconds"),
        "ended_at": T0.isoformat(timespec="seconds"),
        "error": None,
        "stub": True,
    }


def test_failed_run_keeps_its_error_and_falls_back_to_uris() -> None:
    run = row(
        "raw-2",
        "ardp-connector",
        "main",
        status="FAILED",
        status_msg="원천 접속 실패",
        input_uri="/upload/b.pdf",
    )

    record = lineage_record(run, 81)

    assert record["error"] == "원천 접속 실패"
    assert record["input_refs"] == [{"uri": "/upload/b.pdf"}]
    assert record["output_refs"] == []
    assert record["stub"] is False
```

- [ ] **Step 3: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_contents.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'ardp_packager.contents'`

- [ ] **Step 4: 구현**

`backend/ardp-packager/src/contents.py`:

```python
"""봉인 대상 고르기. run 분류, 문서 사슬, `lineage.jsonl` 한 줄을 만든다.

DB 와 S3 를 모르는 순수 로직이다. 규칙은 설계서 §2.3 · §2.6 에 있다.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

COMPLETED = "COMPLETED"
FAILED = "FAILED"
RAW, EXTRACT, SEMANTIC = "raw", "extract", "semantic"

#: `(component_nm, module_nm)` → 팩 안 폴더. 여기 없는 run 은 lineage 에만 기록한다.
FOLDERS: dict[tuple[str, str], str] = {
    ("ardp-connector", "main"): RAW,
    ("ardp-extractor", "main"): EXTRACT,
    ("ardp-domain-agent", "semantic_analysis"): SEMANTIC,
}


@dataclass(frozen=True)
class RunRow:
    """오케스트레이터 run 하나의 최신 시도. `db.Database.runs` 가 한 줄씩 만든다."""

    run_id: str
    component_nm: str
    module_nm: str
    status: str
    attempt_seq: int
    input_uri: str
    output_uri: str | None
    component_version: str | None
    status_msg: str | None
    requested_at: datetime | None
    completed_at: datetime | None
    parent_run_ids: tuple[str, ...]


def lineage_info(status_msg: str | None) -> dict[str, Any] | None:
    """콜백 `status_msg` 가 JSON 객체일 때만 푼다. 오케스트레이터 `_lineage_info` 와 같은 규칙이다."""
    if not status_msg:
        return None
    try:
        value = json.loads(status_msg)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


@dataclass(frozen=True, eq=False)
class Indexed:
    """선택에 필요한 값만 남긴 run. 수만 건을 메모리에 둘 수 있게 작게 유지한다."""

    run_id: str
    component: str
    folder: str | None
    status: str
    output_uri: str | None
    parents: tuple[str, ...]
    roles: dict[str, str | None] = field(default_factory=dict)


def index_entry(run: RunRow) -> Indexed:
    info = lineage_info(run.status_msg) or {}
    outputs = info.get("outputs")
    roles = {
        o["name"]: o.get("role")
        for o in (outputs if isinstance(outputs, list) else [])
        if isinstance(o, dict) and isinstance(o.get("name"), str)
    }
    return Indexed(
        run_id=run.run_id,
        component=run.component_nm,
        folder=FOLDERS.get((run.component_nm, run.module_nm)),
        status=run.status,
        output_uri=run.output_uri,
        parents=run.parent_run_ids,
        roles=roles,
    )


@dataclass(frozen=True, eq=False)
class Document:
    """팩에 넣을 문서 하나. 세 run 이 모두 `COMPLETED` 다."""

    raw: Indexed
    extract: Indexed
    semantic: Indexed

    @property
    def runs(self) -> tuple[Indexed, Indexed, Indexed]:
        return (self.raw, self.extract, self.semantic)


def select_documents(entries: Iterable[Indexed]) -> list[Document]:
    """커넥터 → extractor → semantic 이 모두 성공한 문서를 루트 run_id 순으로 돌려준다."""
    by_id = {e.run_id: e for e in entries}
    children: dict[str, list[Indexed]] = {}
    for entry in by_id.values():
        for parent in entry.parents:
            children.setdefault(parent, []).append(entry)

    def completed_child(parent: Indexed, folder: str) -> Indexed | None:
        found = sorted(
            (c for c in children.get(parent.run_id, []) if c.folder == folder and c.status == COMPLETED),
            key=lambda c: c.run_id,
        )
        return found[0] if found else None

    documents: list[Document] = []
    roots = sorted(
        (e for e in by_id.values() if e.folder == RAW and e.status == COMPLETED),
        key=lambda e: e.run_id,
    )
    for raw in roots:
        extract = completed_child(raw, EXTRACT)
        semantic = completed_child(extract, SEMANTIC) if extract else None
        if extract and semantic:
            documents.append(Document(raw, extract, semantic))
    return documents


def lineage_record(run: RunRow, job_id: int) -> dict[str, Any]:
    """`metadata/lineage.jsonl` 한 줄. `packaged` 는 선택이 끝난 뒤 `pack` 이 채운다."""
    info = lineage_info(run.status_msg) or {}

    def listed(key: str, fallback: list[Any]) -> list[Any]:
        value = info.get(key)
        return value if isinstance(value, list) else fallback

    return {
        "run_id": run.run_id,
        "job_id": job_id,
        "component": run.component_nm,
        "module": run.module_nm,
        "status": run.status,
        "attempt": run.attempt_seq,
        "version": run.component_version,
        "input_refs": listed("inputs", [{"uri": run.input_uri}]),
        "output_refs": listed("outputs", [{"uri": run.output_uri}] if run.output_uri else []),
        "method_refs": listed("steps", []),
        "depends_on_run_ids": list(run.parent_run_ids),
        "started_at": _iso(run.requested_at),
        "ended_at": _iso(run.completed_at),
        "error": run.status_msg if run.status == FAILED else None,
        "stub": info.get("stub") is True,
    }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


__all__ = [
    "COMPLETED",
    "EXTRACT",
    "FOLDERS",
    "RAW",
    "SEMANTIC",
    "Document",
    "Indexed",
    "RunRow",
    "index_entry",
    "lineage_info",
    "lineage_record",
    "select_documents",
]
```

- [ ] **Step 5: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_contents.py`
Expected: 8건 PASS

- [ ] **Step 6: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/contents.py backend/ardp-packager/tests/unit/packager_rows.py backend/ardp-packager/tests/unit/test_contents.py
git commit   # 예: "feat : 패키저 봉인 대상 선택 로직 추가"
```

---

### Task 4: 오케스트레이터 DB 조회와 로컬 DB 통합 테스트

**Files:**
- Create: `backend/ardp-packager/src/db.py`
- Modify: `backend/ardp-packager/pyproject.toml`
- Modify: `uv.lock` (`uv lock` 결과)
- Create: `backend/ardp-packager/.env.test`
- Create: `backend/ardp-packager/tests/integration/conftest.py`
- Test: `backend/ardp-packager/tests/integration/test_db_query.py`

**Interfaces:**
- Consumes: Task 3 의 `RunRow`
- Produces:
  - `RUNS_SQL: str`, `TITLE_SQL: str`, `REQUIRED_COLUMNS: dict[str, tuple[str, ...]]`
  - `JobNotFound(LookupError)`
  - `Database(dsn: str)` — `job_title(job_id) -> str`(없으면 `JobNotFound`), `runs(job_id) -> Iterator[RunRow]`, `missing_columns() -> list[str]`(`"orc_run.status_msg"` 형식)

- [ ] **Step 1: 의존성 추가**

`backend/ardp-packager/pyproject.toml` 의 주석과 `dependencies` 를 아래로 바꾼다.

```toml
# 이 모듈이 직접 쓰는 것만 적는다. 버전은 부모가 관리한다.
# fastapi · uvicorn  HTTP 수신(:8104). 오케스트레이터가 /bundling/execute 를 여기로 보낸다
# httpx              callback_url 로 결과를 보낸다
# boto3              산출물을 S3 게이트웨이에서 읽고 팩을 올린다 (interface.md §2.2)
# psycopg            오케스트레이터 테이블을 읽기 전용으로 조회한다 (설계서 §3)
# pydantic-settings  루트 `.env` 를 읽는 유일한 방법이다 (규칙 1)
dependencies = ["fastapi", "uvicorn", "httpx", "boto3", "psycopg[binary]", "pydantic-settings"]
```

Run: `uv lock` (루트에서)
Expected: `uv.lock` 이 갱신되고 오류 없음. psycopg 는 오케스트레이터가 이미 써서 새 패키지가 추가되지 않을 수 있다.

- [ ] **Step 2: 테스트 DB 설정 파일 작성**

`backend/ardp-packager/.env.test`:

```dotenv
# .env.test. 로컬 통합 테스트(tests/integration)가 쓰는 DB · S3. 로컬 주소뿐이라 커밋한다.
# 접속할 수 없으면 실패가 아니라 skip 이므로 CI 에서는 실행되지 않는다.
#
# DB: 오케스트레이터 테스트 DB 컨테이너(55434)를 함께 쓴다. 테스트가 매번 DROP SCHEMA ardp CASCADE 를
# 실행하므로 오케스트레이터 통합 테스트와 동시에 돌리지 않는다.
#   wsl -d Ubuntu-24.04 -e bash -lc 'cd /mnt/d/workspace_py/AIRDP/backend/ardp-app-orchestrator && docker compose up -d --wait postgres'
# S3:
#   wsl -d Ubuntu-24.04 -e bash -lc 'docker run -d --rm --name packager-s3-test -p 18333:8333 chrislusf/seaweedfs:3.68 server -s3 -s3.port=8333 -dir=/data'
# WSL 은 wsl.exe 프로세스가 모두 끝나면 컨테이너와 함께 내려간다. 테스트 동안 다른 터미널에서
# wsl -d Ubuntu-24.04 -e bash -c "sleep 1800" 으로 세션을 유지한다.
#
# 실행 (FTP 테스트는 pyftpdlib 서버를 테스트 안에서 띄운다. pyftpdlib 가 없으면 skip 이다):
#   UV_PROJECT_ENVIRONMENT="backend/ardp-packager/.venv" uv run --package ardp-packager --with pytest --with pyftpdlib pytest backend/ardp-packager/tests/integration -q
#
# 주소는 127.0.0.1 로 쓴다. localhost 는 Windows 의 Python 이 IPv6 로 먼저 접속해 실패할 수 있다.
ARDP_TEST_PG_DSN=postgresql://ardp:ardp@127.0.0.1:55434/orchestrator
ARDP_TEST_S3_ENDPOINT=http://127.0.0.1:18333
```

- [ ] **Step 3: 통합 테스트 픽스처 작성**

`backend/ardp-packager/tests/integration/conftest.py`:

```python
"""로컬 통합 테스트. 실제 Postgres 와 SeaweedFS 를 쓰고, 없으면 skip 한다.

오케스트레이터 테이블은 오케스트레이터의 실제 DDL 파일로 만든다. 직접 쓴 DDL 은 실제 테이블과
달라져도 통과하기 때문이다(설계서 §6.3). 제품 코드는 이 파일들을 읽지 않는다.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse

import psycopg
import pytest
from psycopg.rows import dict_row
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT = Path(__file__).resolve().parents[2]
_BACKEND = _ROOT.parent
_ORCHESTRATOR_SCHEMA = _BACKEND / "ardp-app-orchestrator" / "schema" / "ddl"
_CONNECTOR_SCHEMA = _BACKEND / "ardp-connector" / "schema"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

#: 커넥터 마이그레이션 기록 테이블. 커넥터 DDL 이 이 테이블에 COMMENT 를 걸어서 먼저 만든다.
#: 오케스트레이터 통합 테스트 conftest 의 `_CONNECTOR_BOOTSTRAP` 과 같은 내용이다.
_CONNECTOR_BOOTSTRAP = """
CREATE SCHEMA IF NOT EXISTS ardp;
CREATE TABLE IF NOT EXISTS ardp.con_migrations (
    filename    text        PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);
"""


class _TestSettings(BaseSettings):
    """테스트가 쓸 DB · S3 주소. 서비스 설정이 아니라서 `.env.test` 를 읽는다."""

    model_config = SettingsConfigDict(
        env_prefix="ARDP_", env_file=_ROOT / ".env.test", extra="ignore"
    )

    test_pg_dsn: str | None = None
    test_s3_endpoint: str | None = None


def _sql_files(folder: Path) -> list[Path]:
    found = sorted(p for p in folder.iterdir() if p.suffix == ".sql") if folder.is_dir() else []
    if not found:
        raise RuntimeError(f"DDL 이 없다: {folder}")
    return found


@pytest.fixture(scope="session")
def test_settings() -> _TestSettings:
    return _TestSettings()


@pytest.fixture(scope="session")
def postgres_dsn(test_settings: _TestSettings) -> str:
    dsn = test_settings.test_pg_dsn
    if not dsn:
        pytest.skip("ARDP_TEST_PG_DSN 이 없다. backend/ardp-packager/.env.test 를 확인한다")
    if urlparse(dsn).hostname not in _LOCAL_HOSTS:
        raise RuntimeError(f"로컬이 아닌 DB 는 거부한다. DROP SCHEMA 를 실행하기 때문이다: {dsn}")
    try:
        psycopg.connect(dsn, connect_timeout=3).close()
    except psycopg.Error as exc:
        pytest.skip(f"테스트 DB 에 접속할 수 없다 ({type(exc).__name__}). .env.test 주석 참고")
    return dsn


@pytest.fixture()
def db(postgres_dsn: str) -> Iterator[psycopg.Connection]:
    """빈 스키마에 커넥터와 오케스트레이터의 실제 DDL 을 적용한 연결. autocommit 이다."""
    conn = psycopg.connect(postgres_dsn, row_factory=dict_row, autocommit=True)
    try:
        conn.execute("DROP SCHEMA IF EXISTS ardp CASCADE")
        conn.execute(_CONNECTOR_BOOTSTRAP)
        for path in _sql_files(_CONNECTOR_SCHEMA) + _sql_files(_ORCHESTRATOR_SCHEMA):
            conn.execute(path.read_text(encoding="utf-8"))
        yield conn
    finally:
        conn.close()


@pytest.fixture()
def make_job(db):
    def _make(title: str = "통합 테스트 Job") -> int:
        row = db.execute(
            "INSERT INTO ardp.orc_job (title, status) VALUES (%s, 'RUNNING') RETURNING job_id",
            (title,),
        ).fetchone()
        return int(row["job_id"])

    return _make


@pytest.fixture()
def make_run(db):
    """run 시도 한 줄을 놓는다. 모듈은 카탈로그(ddl/008)의 이름으로 찾는다."""

    def _make(
        job_id: int,
        component_nm: str,
        module_nm: str,
        run_id: str,
        *,
        status: str,
        attempt_seq: int = 1,
        output_uri: str | None = None,
        status_msg: str | None = None,
    ) -> str:
        module = db.execute(
            "SELECT m.module_id FROM ardp.orc_component_module m"
            " JOIN ardp.orc_component c ON c.component_id = m.component_id"
            " WHERE c.component_nm = %s AND m.module_nm = %s",
            (component_nm, module_nm),
        ).fetchone()
        assert module, f"카탈로그에 {component_nm}/{module_nm} 이 없다"
        db.execute(
            "INSERT INTO ardp.orc_run"
            " (run_id, attempt_seq, job_id, module_id, run_type, input_uri, status,"
            "  output_uri, status_msg, requested_at, completed_at)"
            " VALUES (%s, %s, %s, %s, '1-file', %s, %s, %s, %s, now(), now())",
            (
                run_id,
                attempt_seq,
                job_id,
                int(module["module_id"]),
                f"/upload/{run_id}.pdf",
                status,
                output_uri,
                status_msg,
            ),
        )
        return run_id

    return _make


@pytest.fixture()
def link(db):
    """부모 run 1번 시도에서 자식 run 의 한 시도로 엣지을 놓는다."""

    def _link(job_id: int, parent: str, child: str, child_attempt_seq: int = 1) -> None:
        db.execute(
            "INSERT INTO ardp.orc_run_edge"
            " (job_id, parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq,"
            "  input_uri)"
            " VALUES (%s, %s, 1, %s, %s, %s)",
            (job_id, parent, child, child_attempt_seq, f"s3://ardp/job/{job_id}/{parent}"),
        )

    return _link
```

- [ ] **Step 4: 실패하는 테스트 작성**

`backend/ardp-packager/tests/integration/test_db_query.py`:

```python
"""조회 SQL 이 최신 시도와 그 시도의 엣지만 가져오는지 실제 Postgres 에서 확인한다."""

from __future__ import annotations

from uuid import uuid4

import pytest
from ardp_packager.db import Database, JobNotFound


def _id() -> str:
    return str(uuid4())


def test_only_the_latest_attempt_is_returned(postgres_dsn, make_job, make_run) -> None:
    job = make_job()
    rid = _id()
    make_run(job, "ardp-extractor", "main", rid, status="FAILED", status_msg="첫 시도 실패")
    make_run(
        job,
        "ardp-extractor",
        "main",
        rid,
        status="COMPLETED",
        attempt_seq=2,
        output_uri=f"s3://ardp/job/{job}/2/{rid}/document.json",
    )

    (run,) = list(Database(postgres_dsn).runs(job))

    assert (run.run_id, run.attempt_seq, run.status) == (rid, 2, "COMPLETED")
    assert (run.component_nm, run.module_nm) == ("ardp-extractor", "main")


def test_only_edges_of_the_latest_attempt_are_attached(
    postgres_dsn, make_job, make_run, link
) -> None:
    job = make_job()
    old_parent, new_parent, child = _id(), _id(), _id()
    for parent in (old_parent, new_parent):
        make_run(job, "ardp-connector", "main", parent, status="COMPLETED", output_uri="s3://x/a")
    make_run(job, "ardp-extractor", "main", child, status="FAILED")
    make_run(job, "ardp-extractor", "main", child, status="COMPLETED", attempt_seq=2, output_uri="s3://x/b")
    link(job, old_parent, child, child_attempt_seq=1)
    link(job, new_parent, child, child_attempt_seq=2)

    runs = {r.run_id: r for r in Database(postgres_dsn).runs(job)}

    assert runs[child].parent_run_ids == (new_parent,)
    assert runs[old_parent].parent_run_ids == ()


def test_job_title_and_unknown_job(postgres_dsn, make_job) -> None:
    job = make_job("2026 분기 보고서")
    database = Database(postgres_dsn)

    assert database.job_title(job) == "2026 분기 보고서"
    with pytest.raises(JobNotFound):
        database.job_title(job + 1000)


def test_no_required_column_is_missing(postgres_dsn, db) -> None:
    assert Database(postgres_dsn).missing_columns() == []


def test_a_dropped_column_is_reported(postgres_dsn, db) -> None:
    db.execute("ALTER TABLE ardp.orc_run DROP COLUMN status_msg")

    assert Database(postgres_dsn).missing_columns() == ["orc_run.status_msg"]
```

- [ ] **Step 5: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/integration/test_db_query.py`
Expected: DB 가 떠 있으면 FAIL — `ModuleNotFoundError: No module named 'ardp_packager.db'`. DB 가 없으면 skip 이므로, 먼저 `.env.test` 주석의 명령으로 테스트 DB 를 띄운다:
`wsl -d Ubuntu-24.04 -e bash -lc 'cd /mnt/d/workspace_py/AIRDP/backend/ardp-app-orchestrator && docker compose up -d --wait postgres'` 그리고 다른 터미널에서 `wsl -d Ubuntu-24.04 -e bash -c "sleep 1800"` 로 세션을 유지한다.

- [ ] **Step 6: 구현**

`backend/ardp-packager/src/db.py`:

```python
"""오케스트레이터 DB 읽기. 봉인 대상 run 을 서버 측 커서로 한 줄씩 조회한다.

읽기만 한다. 읽는 테이블과 컬럼은 설계서 §3.3 이고 `REQUIRED_COLUMNS` 와 같아야 한다.
"""

from __future__ import annotations

from collections.abc import Iterator

import psycopg
from psycopg.rows import dict_row

from .contents import RunRow

TITLE_SQL = "SELECT title FROM ardp.orc_job WHERE job_id = %(job_id)s"

#: run 마다 최신 시도 하나와, 그 시도에 연결된 부모 run 목록. 엣지은 시도별로 기록되므로
#: `child_attempt_seq` 조건이 없으면 실패한 이전 시도의 부모가 섞인다.
RUNS_SQL = """
WITH latest AS (
    SELECT DISTINCT ON (run_id) *
      FROM ardp.orc_run
     WHERE job_id = %(job_id)s
     ORDER BY run_id, attempt_seq DESC
)
SELECT l.run_id, c.component_nm, m.module_nm, l.status, l.attempt_seq,
       l.input_uri, l.output_uri, l.component_version, l.status_msg,
       l.requested_at, l.completed_at,
       coalesce(array_agg(e.parent_run_id) FILTER (WHERE e.parent_run_id IS NOT NULL),
                '{}') AS parent_run_ids
  FROM latest l
  JOIN ardp.orc_component_module m ON m.module_id = l.module_id
  JOIN ardp.orc_component c        ON c.component_id = m.component_id
  LEFT JOIN ardp.orc_run_edge e    ON e.child_run_id = l.run_id
                                  AND e.child_attempt_seq = l.attempt_seq
 GROUP BY l.run_id, c.component_nm, m.module_nm, l.status, l.attempt_seq, l.input_uri,
          l.output_uri, l.component_version, l.status_msg, l.requested_at, l.completed_at
"""

#: 패키저가 읽는 테이블과 컬럼. 오케스트레이터가 이름을 바꾸면 `doctor` 가 여기서 찾아낸다.
REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "orc_job": ("job_id", "title"),
    "orc_run": (
        "run_id",
        "attempt_seq",
        "job_id",
        "module_id",
        "status",
        "input_uri",
        "output_uri",
        "component_version",
        "status_msg",
        "requested_at",
        "completed_at",
    ),
    "orc_component_module": ("module_id", "component_id", "module_nm"),
    "orc_component": ("component_id", "component_nm"),
    "orc_run_edge": ("parent_run_id", "child_run_id", "child_attempt_seq"),
}

COLUMNS_SQL = """
SELECT table_name, column_name
  FROM information_schema.columns
 WHERE table_schema = 'ardp' AND table_name = ANY(%(tables)s)
"""

#: 서버 측 커서가 한 번에 가져오는 행 수.
FETCH_SIZE = 2000


class JobNotFound(LookupError):
    """`orc_job` 에 없는 job_id 다."""


class Database:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self._dsn, row_factory=dict_row, connect_timeout=5)

    def job_title(self, job_id: int) -> str:
        with self._connect() as conn:
            row = conn.execute(TITLE_SQL, {"job_id": job_id}).fetchone()
        if row is None:
            raise JobNotFound(f"모르는 job: {job_id}")
        return str(row["title"])

    def runs(self, job_id: int) -> Iterator[RunRow]:
        with self._connect() as conn, conn.cursor(name="bundling_runs") as cur:
            cur.itersize = FETCH_SIZE
            cur.execute(RUNS_SQL, {"job_id": job_id})
            for r in cur:
                yield RunRow(
                    run_id=str(r["run_id"]),
                    component_nm=r["component_nm"],
                    module_nm=r["module_nm"],
                    status=r["status"],
                    attempt_seq=int(r["attempt_seq"]),
                    input_uri=r["input_uri"],
                    output_uri=r["output_uri"],
                    component_version=r["component_version"],
                    status_msg=r["status_msg"],
                    requested_at=r["requested_at"],
                    completed_at=r["completed_at"],
                    parent_run_ids=tuple(str(p) for p in r["parent_run_ids"]),
                )

    def missing_columns(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(COLUMNS_SQL, {"tables": list(REQUIRED_COLUMNS)}).fetchall()
        present = {(r["table_name"], r["column_name"]) for r in rows}
        return [
            f"{table}.{column}"
            for table, columns in REQUIRED_COLUMNS.items()
            for column in columns
            if (table, column) not in present
        ]


__all__ = ["COLUMNS_SQL", "REQUIRED_COLUMNS", "RUNS_SQL", "TITLE_SQL", "Database", "JobNotFound"]
```

- [ ] **Step 7: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests/integration/test_db_query.py`
Expected: DB 가 떠 있으면 5건 PASS. 없으면 5건 SKIP.
Run: `PYTEST backend/ardp-packager/tests`
Expected: 전체 PASS(통합은 환경에 따라 SKIP)

- [ ] **Step 8: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/db.py backend/ardp-packager/pyproject.toml uv.lock backend/ardp-packager/.env.test backend/ardp-packager/tests/integration
git commit   # 예: "feat : 패키저 오케스트레이터 DB 조회 추가"
```

---

### Task 5: 봉인 조립 — tar.gz · manifest · checksums · lineage

**Files:**
- Create: `backend/ardp-packager/src/pack.py`
- Test: `backend/ardp-packager/tests/unit/test_pack.py`

**Interfaces:**
- Consumes: Task 1 `Storage`, Task 2 `PART_SIZE` · `MultipartUpload` · `TarWriter` · `digest_of`, Task 3 `RunRow` · `index_entry` · `lineage_record` · `select_documents` · 상수
- Produces:
  - `Source` 프로토콜(`job_title`, `runs`)
  - `Target(job_id, component_id, run_id, prefix)` + `Target.of(output_uri)`(아니면 `ValueError`) + 속성 `root`, `job_prefix`
  - `NothingToPack(RuntimeError)`, `MissingOutput(RuntimeError)`
  - `Sealed(tar_uri, outputs, documents, runs, steps)`
  - `seal(target, source, storage, *, version, clock=_now, part_size=PART_SIZE) -> Sealed`
  - `build_manifest(target, title, created_at, files) -> dict`, `checksums_text(entries) -> bytes`, `callback_status(sealed, target) -> str`, `prefix_of(output_uri) -> str | None`

- [ ] **Step 1: 실패하는 테스트 작성**

`backend/ardp-packager/tests/unit/test_pack.py`:

```python
"""봉인 결과(tar.gz 와 메타 파일 3개)가 설계서 §2 와 같은지 확인한다."""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import tarfile

import pytest
from ardp_packager.archive import digest_of
from ardp_packager.pack import MissingOutput, NothingToPack, Target, callback_status, seal
from packager_rows import T0, FakeSource, chain, row, store_for

RUN = "7c1e9a02-0000-4000-8000-000000000000"
TARGET = Target.of(f"s3://ardp/job/81/7/{RUN}/")
ROOT = f"81_{RUN}/"


def _seal(rows, store=None):
    store = store or store_for(rows)
    sealed = seal(TARGET, FakeSource(rows), store, version="0.2.0", clock=lambda: T0, part_size=1024)
    return store, sealed


def _members(store, sealed) -> dict[str, bytes]:
    with tarfile.open(fileobj=io.BytesIO(store.objects[sealed.tar_uri]), mode="r:gz") as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers()}


def test_tar_holds_the_documents_then_lineage_manifest_checksums() -> None:
    store, sealed = _seal(chain(1) + chain(2, semantic_status="FAILED"))

    assert sealed.tar_uri == f"{TARGET.prefix}81_{RUN}.tar.gz"
    assert list(_members(store, sealed)) == [
        ROOT + "data/raw/raw-1/doc1.pdf",
        ROOT + "data/extract/ext-1/document.json",
        ROOT + "data/extract/ext-1/구성명세.json",
        ROOT + "data/semantic/sem-1/items.jsonl",
        ROOT + "metadata/lineage.jsonl",
        ROOT + "manifest.json",
        ROOT + "checksums.txt",
    ]


def test_checksums_verify_every_file_but_itself() -> None:
    store, sealed = _seal(chain(1))
    members = _members(store, sealed)

    listed = {}
    for line in members[ROOT + "checksums.txt"].decode().splitlines():
        hexdigest, path = line.split("  ", 1)
        listed[path] = hexdigest

    assert set(listed) == {name[len(ROOT) :] for name in members} - {"checksums.txt"}
    for path, hexdigest in listed.items():
        assert hashlib.sha256(members[ROOT + path]).hexdigest() == hexdigest


def test_manifest_fields() -> None:
    store, sealed = _seal(chain(1))
    manifest = json.loads(_members(store, sealed)[ROOT + "manifest.json"])

    assert manifest["dataset_id"] == 81 and manifest["job_id"] == 81
    assert manifest["version"] == RUN and manifest["dataset_name"] == "2026 보고서"
    assert manifest["dependencies"] == []
    assert manifest["components"] == {
        "raw": {"runs": 1, "files": 1},
        "extract": {"runs": 1, "files": 2},
        "semantic": {"runs": 1, "files": 1},
        "relation": "not_included",
        "ground_truth": "not_run",
        "splits": "not_run",
    }
    files = {f["path"]: f for f in manifest["files"]}
    assert "manifest.json" not in files and "checksums.txt" not in files
    assert files["metadata/lineage.jsonl"]["role"] == "lineage"
    raw = files["data/raw/raw-1/doc1.pdf"]
    assert (raw["role"], raw["component"], raw["run_id"]) == ("source", "ardp-connector", "raw-1")
    assert raw["sha256"] == digest_of("raw-1 본문".encode())


def test_file_roles_follow_the_callback_outputs() -> None:
    raw, ext, sem = chain(1)
    info = json.dumps({"outputs": [{"name": "document.json", "role": "primary"}]})
    rows = [raw, dataclasses.replace(ext, status_msg=info), sem]
    store, sealed = _seal(rows)
    files = {f["path"]: f for f in json.loads(_members(store, sealed)[ROOT + "manifest.json"])["files"]}

    assert files["data/extract/ext-1/document.json"]["role"] == "primary"
    assert files["data/extract/ext-1/구성명세.json"]["role"] is None


def test_lineage_lists_every_run_and_marks_what_was_packaged() -> None:
    bundling = row(RUN, "ardp-packager", "bundling", status="RUNNING")
    store, sealed = _seal(chain(1) + chain(2, semantic_status="FAILED") + [bundling])
    lines = [json.loads(x) for x in _members(store, sealed)[ROOT + "metadata/lineage.jsonl"].splitlines()]

    assert {x["run_id"]: x["packaged"] for x in lines} == {
        "raw-1": True,
        "ext-1": True,
        "sem-1": True,
        "raw-2": False,
        "ext-2": False,
        "sem-2": False,
    }


def test_sidecars_match_the_tar_copies() -> None:
    store, sealed = _seal(chain(1))
    members = _members(store, sealed)

    for name in ("manifest.json", "checksums.txt", "metadata/lineage.jsonl"):
        assert store.objects[TARGET.prefix + name] == members[ROOT + name]


def test_callback_status_follows_lineage_info() -> None:
    store, sealed = _seal(chain(1))
    body = json.loads(callback_status(sealed, TARGET))

    primary = body["outputs"][0]
    assert primary["role"] == "primary" and primary["uri"] == sealed.tar_uri
    assert primary["sha256"] == digest_of(store.objects[sealed.tar_uri])
    assert primary["bytes"] == len(store.objects[sealed.tar_uri])
    assert [o["name"] for o in body["outputs"][1:]] == [
        "manifest.json",
        "checksums.txt",
        "metadata/lineage.jsonl",
    ]
    assert body["inputs"] == [{"uri": "s3://ardp/job/81/", "documents": 1, "runs": 3}]
    assert [s["name"] for s in body["steps"]] == ["query", "archive", "seal"]


def test_nothing_to_pack_starts_no_upload() -> None:
    store = store_for(chain(1, semantic_status="FAILED"))

    with pytest.raises(NothingToPack):
        _seal(chain(1, semantic_status="FAILED"), store)
    assert store.open_uploads == 0 and store.aborted == []


def test_completed_run_with_empty_folder_fails_and_aborts() -> None:
    rows = chain(1)
    store = store_for(rows)
    del store.objects[rows[2].output_uri]  # semantic 폴더를 비운다

    with pytest.raises(MissingOutput):
        _seal(rows, store)
    assert f"{TARGET.prefix}81_{RUN}.tar.gz" not in store.objects
    assert store.aborted == [f"{TARGET.prefix}81_{RUN}.tar.gz"]


def test_completed_run_without_output_uri_fails() -> None:
    raw, ext, sem = chain(1)
    rows = [raw, ext, dataclasses.replace(sem, output_uri=None)]

    with pytest.raises(MissingOutput):
        _seal(rows, store_for([raw, ext]))


def test_target_refuses_an_output_uri_that_is_not_a_run_prefix() -> None:
    with pytest.raises(ValueError):
        Target.of("s3://ardp/job/81/")
```

- [ ] **Step 2: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_pack.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'ardp_packager.pack'`

- [ ] **Step 3: 구현**

`backend/ardp-packager/src/pack.py`:

```python
"""봉인. 대상 run 을 골라 tar.gz 하나와 메타 파일 3개를 만든다 (설계서 §2 · §4)."""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import IO, Any, Protocol

from .archive import PART_SIZE, MultipartUpload, TarWriter, digest_of
from .contents import (
    EXTRACT,
    RAW,
    SEMANTIC,
    Document,
    RunRow,
    index_entry,
    lineage_record,
    select_documents,
)
from .storage import Storage

_RUN_PREFIX = re.compile(
    r"^s3://[^/]+/job/(?P<job>\d+)/(?P<component>\d+)/(?P<run>[0-9a-f-]{36})/$"
)
_PACKAGER = "ardp-packager"


class Source(Protocol):
    """봉인 대상 run 을 읽는 쪽. 운영은 `db.Database`, 테스트와 `demo` 는 메모리 구현이다."""

    def job_title(self, job_id: int) -> str: ...
    def runs(self, job_id: int) -> Iterator[RunRow]: ...


@dataclass(frozen=True)
class Target:
    """`output_uri` 에서 읽은 봉인 대상. 요청 본문에 job_id · run_id 가 없어 경로에서 읽는다."""

    job_id: int
    component_id: int
    run_id: str
    prefix: str

    @classmethod
    def of(cls, output_uri: str) -> Target:
        m = _RUN_PREFIX.match(output_uri)
        if not m:
            raise ValueError(
                "output_uri 가 run 프리픽스 모양(s3://…/job/{job}/{component}/{run}/)이 "
                f"아니다: {output_uri!r}"
            )
        return cls(int(m["job"]), int(m["component"]), m["run"], output_uri)

    @property
    def root(self) -> str:
        return f"{self.job_id}_{self.run_id}"

    @property
    def job_prefix(self) -> str:
        return self.prefix.split("/job/", 1)[0] + f"/job/{self.job_id}/"


class NothingToPack(RuntimeError):
    """semantic 까지 성공한 문서가 없다."""


class MissingOutput(RuntimeError):
    """성공한 run 인데 산출물 위치가 없거나 그 폴더가 비어 있다."""


@dataclass(frozen=True)
class Sealed:
    """봉인 결과. 콜백 `status_msg` 의 재료다."""

    tar_uri: str
    outputs: list[dict[str, Any]]
    documents: int
    runs: int
    steps: list[dict[str, Any]]


def _now() -> datetime:
    return datetime.now(UTC)


def seal(
    target: Target,
    source: Source,
    storage: Storage,
    *,
    version: str,
    clock: Callable[[], datetime] = _now,
    part_size: int = PART_SIZE,
) -> Sealed:
    """대상 run 을 조회하고 선택한 문서의 파일을 tar.gz 로 봉인한다.

    Raises:
        NothingToPack: 포함할 문서가 0건이다.
        MissingOutput: 포함할 run 의 산출물이 없다. 업로드는 취소된다.
        SizeMismatch: S3 목록과 실제 읽은 크기가 다르다. 업로드는 취소된다.
    """
    tool = f"{_PACKAGER}/{version}"
    query_started = clock()
    title = source.job_title(target.job_id)
    entries = []
    with tempfile.TemporaryFile() as pending, tempfile.TemporaryFile() as lineage:
        for run in source.runs(target.job_id):
            if run.run_id == target.run_id:
                continue  # 봉인 중인 자기 run 은 기록하지 않는다
            entries.append(index_entry(run))
            pending.write(_line(lineage_record(run, target.job_id)))
        steps = [_step("query", tool, query_started, clock())]

        documents = select_documents(entries)
        if not documents:
            raise NothingToPack("봉인 대상 문서 없음")
        packaged = {r.run_id for d in documents for r in d.runs}
        lineage_size = _mark_packaged(pending, lineage, packaged)

        archive_started = clock()
        tar_uri = f"{target.prefix}{target.root}.tar.gz"
        upload = MultipartUpload(storage, tar_uri, part_size=part_size)
        try:
            tar = TarWriter(upload, target.root, mtime=archive_started.timestamp())
            files = _add_documents(tar, storage, documents)
            lineage_sha = tar.add_stream("metadata/lineage.jsonl", lineage_size, lineage)
            files.append(
                _file("metadata/lineage.jsonl", "lineage", _PACKAGER, target.run_id, lineage_size, lineage_sha)
            )
            manifest = _json(build_manifest(target, title, archive_started, files))
            manifest_sha = tar.add_bytes("manifest.json", manifest)
            checksums = checksums_text(
                [(f["sha256"], f["path"]) for f in files] + [(manifest_sha, "manifest.json")]
            )
            tar.add_bytes("checksums.txt", checksums)
            tar.close()
            tar_sha = upload.complete()
        except BaseException:
            upload.abort()
            raise
        steps.append(_step("archive", tool, archive_started, clock()))

        seal_started = clock()
        lineage.seek(0)
        storage.upload(target.prefix + "metadata/lineage.jsonl", lineage)
        storage.put(target.prefix + "manifest.json", manifest)
        storage.put(target.prefix + "checksums.txt", checksums)
        steps.append(_step("seal", tool, seal_started, clock()))

    outputs = [
        _output(tar_uri, f"{target.root}.tar.gz", upload.bytes, tar_sha, "primary"),
        _output(target.prefix + "manifest.json", "manifest.json", len(manifest), manifest_sha, "artifact"),
        _output(target.prefix + "checksums.txt", "checksums.txt", len(checksums), digest_of(checksums), "artifact"),
        _output(
            target.prefix + "metadata/lineage.jsonl",
            "metadata/lineage.jsonl",
            lineage_size,
            lineage_sha,
            "artifact",
        ),
    ]
    return Sealed(tar_uri, outputs, len(documents), len(entries), steps)


def build_manifest(
    target: Target, title: str, created_at: datetime, files: list[dict[str, Any]]
) -> dict[str, Any]:
    def component(folder: str) -> dict[str, int]:
        mine = [f for f in files if f["path"].startswith(f"data/{folder}/")]
        return {"runs": len({f["run_id"] for f in mine}), "files": len(mine)}

    return {
        "dataset_id": target.job_id,
        "dataset_name": title,
        "version": target.run_id,
        "job_id": target.job_id,
        "created_at": created_at.isoformat(timespec="seconds"),
        "components": {
            RAW: component(RAW),
            EXTRACT: component(EXTRACT),
            SEMANTIC: component(SEMANTIC),
            "relation": "not_included",
            "ground_truth": "not_run",
            "splits": "not_run",
        },
        "dependencies": [],
        "files": files,
    }


def checksums_text(entries: Iterable[tuple[str, str]]) -> bytes:
    """`sha256sum -c` 형식. 해시는 접두사 없이 64자, 공백 2칸, 경로 순서다."""
    return "".join(f"{sha.removeprefix('sha256:')}  {path}\n" for sha, path in entries).encode(
        "utf-8"
    )


def callback_status(sealed: Sealed, target: Target) -> str:
    """콜백 `status_msg` (LINEAGE_INFO). `inputs` 는 목록 대신 요약만 포함한다 (설계서 §4.2)."""
    return json.dumps(
        {
            "outputs": sealed.outputs,
            "inputs": [
                {"uri": target.job_prefix, "documents": sealed.documents, "runs": sealed.runs}
            ],
            "steps": sealed.steps,
        },
        ensure_ascii=False,
    )


def prefix_of(output_uri: str | None) -> str | None:
    """run 의 S3 폴더. 콜백 `output_uri` 는 대표 파일 하나라 그 파일의 폴더를 쓴다."""
    if not output_uri or not output_uri.startswith("s3://"):
        return None
    return output_uri if output_uri.endswith("/") else output_uri.rsplit("/", 1)[0] + "/"


def _add_documents(
    tar: TarWriter, storage: Storage, documents: list[Document]
) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    for document in documents:
        for run in document.runs:
            prefix = prefix_of(run.output_uri)
            if prefix is None:
                raise MissingOutput(f"{run.run_id}: 성공한 run 에 output_uri 가 없다")
            objects = sorted(storage.list(prefix), key=lambda o: o.name)
            if not objects:
                raise MissingOutput(f"{run.run_id}: {prefix} 에 파일이 없다")
            for obj in objects:
                path = f"data/{run.folder}/{run.run_id}/{obj.name}"
                with closing(storage.open(obj.uri)) as body:
                    sha = tar.add_stream(path, obj.size, body)
                role = "source" if run.folder == RAW else run.roles.get(obj.name)
                files.append(_file(path, role, run.component, run.run_id, obj.size, sha))
    return files


def _mark_packaged(pending: IO[bytes], out: IO[bytes], packaged: set[str]) -> int:
    """조회 중에 쓴 lineage 를 다시 읽어 `packaged` 를 채운다. 최종 파일 크기를 돌려준다."""
    pending.seek(0)
    for raw in pending:
        record = json.loads(raw)
        record["packaged"] = record["run_id"] in packaged
        out.write(_line(record))
    size = out.tell()
    out.seek(0)
    return size


def _file(
    path: str, role: str | None, component: str, run_id: str, size: int, sha: str
) -> dict[str, Any]:
    return {
        "path": path,
        "role": role,
        "component": component,
        "run_id": run_id,
        "bytes": size,
        "sha256": sha,
    }


def _output(uri: str, name: str, size: int, sha: str, role: str) -> dict[str, Any]:
    return {"uri": uri, "name": name, "bytes": size, "sha256": sha, "role": role}


def _step(name: str, tool: str, started: datetime, ended: datetime) -> dict[str, Any]:
    return {
        "name": name,
        "tool": tool,
        "started_at": started.isoformat(timespec="seconds"),
        "ended_at": ended.isoformat(timespec="seconds"),
    }


def _line(record: dict[str, Any]) -> bytes:
    return (json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def _json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")


__all__ = [
    "MissingOutput",
    "NothingToPack",
    "Sealed",
    "Source",
    "Target",
    "build_manifest",
    "callback_status",
    "checksums_text",
    "prefix_of",
    "seal",
]
```

- [ ] **Step 4: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_pack.py`
Expected: 11건 PASS

- [ ] **Step 5: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/src/pack.py backend/ardp-packager/tests/unit/test_pack.py
git commit   # 예: "feat : 패키저 tar.gz 봉인 조립 추가"
```

---

### Task 6: 서비스 API 교체 · 콜백 재시도 · 설정 변경 · 기존 조립 삭제

**Files:**
- Modify: `backend/ardp-packager/src/service.py` (전체 교체)
- Modify: `backend/ardp-packager/src/settings.py` (전체 교체)
- Modify: `backend/ardp-packager/src/storage.py` (`S3Storage.get` 삭제)
- Delete: `backend/ardp-packager/src/assemble.py`
- Delete: `backend/ardp-packager/tests/unit/test_assemble_from_lineage.py`
- Modify: `backend/ardp-packager/tests/unit/test_service_surface.py` (전체 교체)
- Create: `backend/ardp-packager/tests/unit/test_settings.py`

**Interfaces:**
- Consumes: Task 4 `Database`, Task 5 `Source` · `Target` · `seal` · `callback_status`, Task 1 `S3Storage` · `Storage`
- Produces:
  - `PackagerSettings` 필드: `packager_port=8104`, `pg_dsn: str`, `s3_endpoint: str`, `s3_bucket="ardp"`, `s3_access_key=""`, `s3_secret_key=""`, `s3_region="us-east-1"`, `log_level="INFO"`
  - `service.VERSION = "0.2.0"`, `service.COMPONENT`, `service.RUNS`, `service.CALLBACK_ATTEMPTS = 3`
  - `service.create_app(settings=None, *, storage=None, source=None) -> FastAPI`
  - `service._callback(url, body) -> None`, `service._sleep`(테스트에서 바꾼다)
  - `service.main()`

- [ ] **Step 1: 실패하는 테스트 작성**

`backend/ardp-packager/tests/unit/test_settings.py`:

```python
"""패키저 설정이 루트 `.env` 의 공용 DB 키를 읽는지 확인한다."""

from __future__ import annotations

from ardp_packager.settings import PackagerSettings


def test_settings_read_the_shared_db_key(monkeypatch) -> None:
    monkeypatch.setenv("ARDP_PG_DSN", "postgresql://u:p@db:5432/ardp")
    monkeypatch.setenv("ARDP_S3_ENDPOINT", "http://s3")

    settings = PackagerSettings(_env_file=None)

    assert settings.pg_dsn == "postgresql://u:p@db:5432/ardp"
    assert settings.s3_bucket == "ardp"
    assert not hasattr(settings, "orchestrator_callback_url")
```

`backend/ardp-packager/tests/unit/test_service_surface.py` 전체를 아래로 바꾼다:

```python
"""서비스 API — interface.md §2.2 의 모양과 콜백 재시도 규칙을 확인한다."""

from __future__ import annotations

import json

import httpx
from ardp_packager import service
from ardp_packager.settings import PackagerSettings
from fastapi.testclient import TestClient
from packager_rows import FakeSource, chain, store_for

OUTPUT = "s3://ardp/job/81/7/7c1e9a02-0000-4000-8000-000000000000/"


def _client(store, source=None) -> TestClient:
    settings = PackagerSettings(
        pg_dsn="postgresql://u@db.test:5432/ardp", s3_endpoint="http://s3.test", _env_file=None
    )
    return TestClient(service.create_app(settings, storage=store, source=source or FakeSource([])))


def _execute(client: TestClient, path: str, **extra) -> httpx.Response:
    body = {
        "input_uri": "s3://ardp/job/81/",
        "output_uri": OUTPUT,
        "callback_url": "http://cb",
        **extra,
    }
    return client.post(path, json=body)


def _capture(monkeypatch) -> list[tuple[str, dict]]:
    sent: list[tuple[str, dict]] = []
    monkeypatch.setattr(service, "_callback", lambda url, body: sent.append((url, body)))
    return sent


def test_health_names_the_runs_it_opens() -> None:
    body = _client(store_for([])).get("/health").json()

    assert body == {
        "status": "ok",
        "component": "ardp-packager",
        "component_version": "0.2.0",
        "runs": ["bundling", "publishing"],
    }


def test_bundling_refuses_an_output_uri_that_is_not_a_run_prefix() -> None:
    r = _execute(_client(store_for([])), "/bundling/execute", output_uri="s3://ardp/job/81/")

    assert r.status_code == 422 and r.json()["accepted"] is False


def test_bundling_seals_and_calls_back(monkeypatch) -> None:
    rows = chain(1)
    sent = _capture(monkeypatch)

    r = _execute(_client(store_for(rows), FakeSource(rows)), "/bundling/execute")

    assert r.status_code == 202 and r.json() == {"accepted": True, "component_version": "0.2.0"}
    ((url, body),) = sent
    assert url == "http://cb" and body["status"] == "COMPLETED"
    assert body["output_uri"] == OUTPUT + "81_7c1e9a02-0000-4000-8000-000000000000.tar.gz"
    assert body["component_version"] == "0.2.0"
    assert json.loads(body["status_msg"])["outputs"][0]["role"] == "primary"


def test_bundling_failure_is_reported(monkeypatch) -> None:
    rows = chain(1, semantic_status="FAILED")
    sent = _capture(monkeypatch)

    _execute(_client(store_for(rows), FakeSource(rows)), "/bundling/execute")

    ((_, body),) = sent
    assert body["status"] == "FAILED" and body["output_uri"] is None
    assert "봉인 대상 문서 없음" in body["status_msg"]


def test_publishing_leaves_a_pointer_to_the_tarball(monkeypatch) -> None:
    store = store_for([])
    sent = _capture(monkeypatch)
    pack = OUTPUT + "81_7c1e9a02-0000-4000-8000-000000000000.tar.gz"

    r = _execute(
        _client(store),
        "/publishing/execute",
        input_uri=pack,
        output_uri="s3://ardp/job/81/7/bbbbbbbb-0000-4000-8000-000000000000/",
        parameters={"job_connection_id": 12},
    )

    assert r.status_code == 202
    ((_, body),) = sent
    assert body["status"] == "COMPLETED"
    pointer = json.loads(store.objects[body["output_uri"]])
    assert pointer["pack_uri"] == pack and pointer["job_connection_id"] == 12
    assert pointer["delivered"] is False


def test_callback_retries_5xx_then_stops_on_success(monkeypatch) -> None:
    calls: list[str] = []

    def post(url, json, timeout):  # noqa: A002
        calls.append(url)
        return httpx.Response(503 if len(calls) < 3 else 200)

    monkeypatch.setattr(service.httpx, "post", post)
    monkeypatch.setattr(service, "_sleep", lambda seconds: None)

    service._callback("http://cb", {})

    assert len(calls) == 3


def test_callback_does_not_retry_4xx(monkeypatch) -> None:
    calls: list[str] = []

    def post(url, json, timeout):  # noqa: A002
        calls.append(url)
        return httpx.Response(422)

    monkeypatch.setattr(service.httpx, "post", post)
    monkeypatch.setattr(service, "_sleep", lambda seconds: None)

    service._callback("http://cb", {})

    assert len(calls) == 1


def test_callback_gives_up_quietly_when_unreachable(monkeypatch) -> None:
    calls: list[str] = []

    def post(url, json, timeout):  # noqa: A002
        calls.append(url)
        raise httpx.ConnectError("연결 거부")

    monkeypatch.setattr(service.httpx, "post", post)
    monkeypatch.setattr(service, "_sleep", lambda seconds: None)

    service._callback("http://cb", {})

    assert len(calls) == 3
```

- [ ] **Step 2: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_settings.py backend/ardp-packager/tests/unit/test_service_surface.py`
Expected: FAIL — `pg_dsn` 필드 없음(ValidationError 또는 AttributeError), `create_app()` 에 `source` 인자 없음

- [ ] **Step 3: 설정 교체**

`backend/ardp-packager/src/settings.py`:

```python
"""패키저가 직접 읽는 설정. 소스는 루트 `.env` 하나다 (규칙 1).

키 이름은 `ARDP_` + 필드명이다. `test_02_config` 가 코드가 읽는데 `.env.example` 에 없는 키를 잡는다.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")


class PackagerSettings(BaseSettings):
    """어느 DB 에서 대상을 읽고, 어느 S3 에 팩을 놓고, 어느 포트로 받는가."""

    model_config = _ENV

    #: 오케스트레이터가 `POST /bundling/execute` 를 보내는 포트다.
    packager_port: int = 8104

    #: 오케스트레이터 테이블을 읽기 전용으로 조회한다 (설계서 §3). 커넥터와 같은 키다.
    pg_dsn: str

    s3_endpoint: str
    #: `doctor` 가 멀티파트 업로드를 시험할 버킷이다. 봉인 자체는 `output_uri` 의 버킷을 쓴다.
    s3_bucket: str = "ardp"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"

    log_level: str = "INFO"


__all__ = ["PackagerSettings"]
```

- [ ] **Step 4: 서비스 교체**

`backend/ardp-packager/src/service.py`:

```python
"""패키저 HTTP 서비스 (:8104). interface.md §2.2 의 컨테이너 쪽 API이다.

    GET  /health               200 {status, component, component_version, runs}
    POST /bundling/execute     202 → 봉인 후 callback_url 로 결과 전송
    POST /publishing/execute   202 → 팩 포인터를 남기고 callback_url 로 결과 전송

202 는 요청을 받았다는 뜻이고, 실제 작업은 응답 뒤에 실행한다.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import httpx
from fastapi import BackgroundTasks, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .db import Database
from .pack import Source, Target, callback_status, seal
from .settings import PackagerSettings
from .storage import S3Storage, Storage

VERSION = "0.2.0"
COMPONENT = "ardp-packager"
RUNS = ("bundling", "publishing")
#: 콜백 전송 시도 횟수. 연결 오류와 5xx 만 다시 시도한다 (component-surface.md §4).
CALLBACK_ATTEMPTS = 3
log = logging.getLogger(COMPONENT)
_sleep = time.sleep


class ExecuteIn(BaseModel):
    input_uri: str
    output_uri: str = Field(description="run 프리픽스입니다. 슬래시로 끝납니다")
    callback_url: str
    parameters: dict[str, Any] = Field(default_factory=dict)


def create_app(
    settings: PackagerSettings | None = None,
    *,
    storage: Storage | None = None,
    source: Source | None = None,
) -> FastAPI:
    config = settings or PackagerSettings()
    store = storage or S3Storage(
        endpoint=config.s3_endpoint,
        access_key=config.s3_access_key,
        secret_key=config.s3_secret_key,
        region=config.s3_region,
    )
    rows = source or Database(config.pg_dsn)
    app = FastAPI(title=COMPONENT, version=VERSION, summary="팩 봉인(bundling) · 발행(publishing)")

    @app.get("/health")
    def health() -> dict[str, Any]:
        """요청을 받을 수 있으면 200 을 반환합니다."""
        return {
            "status": "ok",
            "component": COMPONENT,
            "component_version": VERSION,
            "runs": list(RUNS),
        }

    @app.post("/bundling/execute", status_code=202)
    def bundling(request: ExecuteIn, tasks: BackgroundTasks) -> JSONResponse:
        """Job 의 산출물을 tar.gz 로 봉인합니다.

        `output_uri` 가 run 프리픽스(`s3://…/job/{job}/{component}/{run}/`)가 아니면 422 를
        반환합니다. 결과는 `callback_url` 로 한 번 보냅니다.
        """
        try:
            target = Target.of(request.output_uri)
        except ValueError as exc:
            return JSONResponse(status_code=422, content={"accepted": False, "error": str(exc)})
        tasks.add_task(_bundle, store, rows, target, request)
        return JSONResponse(status_code=202, content={"accepted": True, "component_version": VERSION})

    @app.post("/publishing/execute", status_code=202)
    def publishing(request: ExecuteIn, tasks: BackgroundTasks) -> JSONResponse:
        """봉인된 팩의 위치를 포인터로 남깁니다. 목적지 전송은 아직 하지 않습니다."""
        tasks.add_task(_publish, store, request)
        return JSONResponse(status_code=202, content={"accepted": True, "component_version": VERSION})

    return app


def _bundle(store: Storage, source: Source, target: Target, request: ExecuteIn) -> None:
    try:
        sealed = seal(target, source, store, version=VERSION)
    except Exception as exc:  # noqa: BLE001  어떤 오류든 실패 콜백으로 알린다
        log.exception("봉인 실패 %s", target.prefix)
        _callback(request.callback_url, _failed(f"봉인 실패: {type(exc).__name__}: {exc}"))
        return
    log.info("봉인 %s 문서 %d건 → %s", target.prefix, sealed.documents, sealed.tar_uri)
    _callback(
        request.callback_url,
        {
            "status": "COMPLETED",
            "status_msg": callback_status(sealed, target),
            "output_uri": sealed.tar_uri,
            "component_version": VERSION,
        },
    )


def _publish(store: Storage, request: ExecuteIn) -> None:
    """팩 위치만 기록한다. 목적지 전송은 2차 설계에서 구현한다 (설계서 §7)."""
    pointer = {
        "pack_uri": request.input_uri,
        "job_connection_id": request.parameters.get("job_connection_id"),
        "delivered": False,
        "note": "목적지 전송은 아직 구현되지 않았다. 팩 위치만 기록한다",
    }
    uri = request.output_uri + "published.json"
    try:
        store.put(uri, json.dumps(pointer, ensure_ascii=False, indent=2).encode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        log.exception("발행 실패 %s", request.input_uri)
        _callback(request.callback_url, _failed(f"발행 실패: {type(exc).__name__}: {exc}"))
        return
    _callback(
        request.callback_url,
        {
            "status": "COMPLETED",
            "status_msg": json.dumps(pointer, ensure_ascii=False),
            "output_uri": uri,
            "component_version": VERSION,
        },
    )


def _failed(message: str) -> dict[str, Any]:
    return {"status": "FAILED", "status_msg": message, "output_uri": None, "component_version": VERSION}


def _callback(url: str, body: dict[str, Any]) -> None:
    """결과를 콜백으로 보낸다. 연결 오류와 5xx 는 다시 시도하고 4xx 는 바로 멈춘다."""
    for attempt in range(1, CALLBACK_ATTEMPTS + 1):
        try:
            response = httpx.post(url, json=body, timeout=30)
        except httpx.HTTPError as exc:
            log.warning("콜백 연결 실패 %s (%d/%d): %s", url, attempt, CALLBACK_ATTEMPTS, exc)
        else:
            if response.status_code < 500:
                log.info("콜백 %s %s", response.status_code, url)
                return
            log.warning("콜백 %s (%d/%d) %s", response.status_code, attempt, CALLBACK_ATTEMPTS, url)
        if attempt < CALLBACK_ATTEMPTS:
            _sleep(2**attempt)
    log.error("콜백 전송을 포기했다 %s", url)


def main() -> None:
    """`ardp-packager` 명령. 포트는 `.env` 에서 읽는다."""
    import uvicorn

    settings = PackagerSettings()
    logging.basicConfig(level=settings.log_level.upper())
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",  # noqa: S104
        port=settings.packager_port,
        log_level=settings.log_level.lower(),
    )


__all__ = ["COMPONENT", "VERSION", "create_app", "main"]
```

- [ ] **Step 5: 기존 조립 삭제와 저장소 정리**

```bash
git rm backend/ardp-packager/src/assemble.py backend/ardp-packager/tests/unit/test_assemble_from_lineage.py
```

`backend/ardp-packager/src/storage.py` 에서 `S3Storage.get` 메서드(아래 3줄)를 삭제한다.

```python
    def get(self, uri: str) -> bytes:
        bucket, key = split(uri)
        return self._client.get_object(Bucket=bucket, Key=key)["Body"].read()
```

Run: `grep -rn "assemble\|\.get(" backend/ardp-packager/src`
Expected: `assemble` 참조 없음. `.get(` 은 dict 의 `.get` 만 남는다(`contents.py`, `service.py`, `pack.py`).

- [ ] **Step 6: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests`
Expected: 단위 테스트 전부 PASS. `__main__.py` 는 아직 `bundle.py` 를 쓰지만 테스트가 import 하지 않으므로 영향 없다.

- [ ] **Step 7: 커밋 지점 (사용자 요청 시)**

```bash
git add -A backend/ardp-packager
git commit   # 예: "feat : 패키저 봉인을 tar.gz 방식으로 교체"
```

---

### Task 7: doctor · demo 재작성과 기존 팩 코드 삭제

**Files:**
- Modify: `backend/ardp-packager/src/__main__.py` (전체 교체)
- Delete: `backend/ardp-packager/src/bundle.py`, `codec.py`, `contract.py`
- Test: `backend/ardp-packager/tests/unit/test_console_commands.py`

**Interfaces:**
- Consumes: Task 1 `MemoryStorage` · `S3Storage`, Task 3 `RunRow`, Task 4 `Database`, Task 5 `Target` · `seal`, Task 6 `PackagerSettings`
- Produces: `__main__.doctor() -> int`, `__main__.demo() -> int`, `__main__.serve() -> int`

- [ ] **Step 1: 실패하는 테스트 작성**

`backend/ardp-packager/tests/unit/test_console_commands.py`:

```python
"""`python -m src doctor · demo` 가 의존 대상을 항목별로 알리는지 확인한다."""

from __future__ import annotations

import importlib

from ardp_packager.settings import PackagerSettings

cli = importlib.import_module("ardp_packager.__main__")


def _settings() -> PackagerSettings:
    return PackagerSettings(
        pg_dsn="postgresql://u@db.test:5432/ardp", s3_endpoint="http://s3.test", _env_file=None
    )


class _Store:
    def __init__(self, **kwargs) -> None:
        pass

    def start_multipart(self, uri: str) -> str:
        return "upload-1"

    def abort_multipart(self, uri: str, upload_id: str) -> None:
        pass


def _with(monkeypatch, database) -> None:
    monkeypatch.setattr(cli, "PackagerSettings", _settings)
    monkeypatch.setattr(cli, "Database", database)
    monkeypatch.setattr(cli, "S3Storage", _Store)


def test_demo_builds_a_pack_without_db_or_s3(capsys) -> None:
    assert cli.demo() == 0

    out = capsys.readouterr().out
    assert "data/raw/" in out and "manifest.json" in out and "checksums.txt" in out


def test_doctor_passes_when_everything_answers(monkeypatch, capsys) -> None:
    class Healthy:
        def __init__(self, dsn: str) -> None:
            pass

        def missing_columns(self) -> list[str]:
            return []

    _with(monkeypatch, Healthy)

    assert cli.doctor() == 0
    assert "설 수 있다" in capsys.readouterr().out


def test_doctor_names_a_db_failure(monkeypatch, capsys) -> None:
    class Broken:
        def __init__(self, dsn: str) -> None:
            pass

        def missing_columns(self) -> list[str]:
            raise OSError("연결 거부")

    _with(monkeypatch, Broken)

    assert cli.doctor() == 1
    out = capsys.readouterr().out
    assert "DB 접속" in out and "연결 거부" in out and "S3 멀티파트" in out


def test_doctor_lists_missing_columns(monkeypatch, capsys) -> None:
    class Drifted:
        def __init__(self, dsn: str) -> None:
            pass

        def missing_columns(self) -> list[str]:
            return ["orc_run.status_msg"]

    _with(monkeypatch, Drifted)

    assert cli.doctor() == 1
    assert "orc_run.status_msg" in capsys.readouterr().out
```

- [ ] **Step 2: 실패 확인**

Run: `PYTEST backend/ardp-packager/tests/unit/test_console_commands.py`
Expected: FAIL — `AttributeError: module 'ardp_packager.__main__' has no attribute 'Database'`

- [ ] **Step 3: 구현**

`backend/ardp-packager/src/__main__.py`:

```python
"""`python -m src` 진입점. `doctor` · `demo` · `serve` 를 제공한다.

`doctor` 는 DB · 오케스트레이터 테이블 · S3 멀티파트에 하나씩 접속해 본다.
`demo` 는 DB 와 S3 없이 샘플 run 으로 팩을 만들어 파일 목록을 보여준다.
"""

from __future__ import annotations

import io
import json
import tarfile
from collections.abc import Iterator
from datetime import UTC, datetime
from urllib.parse import urlparse

from pydantic import ValidationError

from .console import line, run
from .contents import RunRow
from .db import Database
from .pack import Target, seal
from .settings import PackagerSettings
from .storage import MemoryStorage, S3Storage

_DEMO_JOB = 81
_DEMO_RUN = "7c1e9a02-0000-4000-8000-000000000000"
_DEMO_AT = datetime(2026, 10, 13, 1, 0, tzinfo=UTC)


def doctor() -> int:
    try:
        settings = PackagerSettings()
    except ValidationError as exc:
        line("설정", f"루트 .env 를 확인한다: {exc.error_count()}개 오류", False)
        return 1

    ok = True
    dsn = urlparse(settings.pg_dsn)
    where = f"{dsn.hostname}:{dsn.port}{dsn.path}"
    try:
        missing = Database(settings.pg_dsn).missing_columns()
    except Exception as exc:  # noqa: BLE001  무엇이 안 되는지 항목별로 보여준다
        line("DB 접속", f"{where}  {type(exc).__name__}: {exc}", False)
        ok = False
    else:
        line("DB 접속", where, True)
        line("오케스트레이터 테이블·컬럼", "누락: " + ", ".join(missing) if missing else "전부 있음", not missing)
        ok = ok and not missing

    store = S3Storage(
        endpoint=settings.s3_endpoint,
        access_key=settings.s3_access_key,
        secret_key=settings.s3_secret_key,
        region=settings.s3_region,
    )
    probe = f"s3://{settings.s3_bucket}/_doctor/ardp-packager"
    try:
        store.abort_multipart(probe, store.start_multipart(probe))
    except Exception as exc:  # noqa: BLE001
        line("S3 멀티파트", f"{settings.s3_endpoint}  {type(exc).__name__}: {exc}", False)
        ok = False
    else:
        line("S3 멀티파트", f"{settings.s3_endpoint} 버킷 {settings.s3_bucket}", True)

    print("  설 수 있다" if ok else "  설 수 없다")
    return 0 if ok else 1


def _demo_row(run_id: str, component: str, module: str, folder: str, parents: tuple[str, ...]) -> RunRow:
    return RunRow(
        run_id=run_id,
        component_nm=component,
        module_nm=module,
        status="COMPLETED",
        attempt_seq=1,
        input_uri="/upload/report.pdf",
        output_uri=f"s3://ardp/job/{_DEMO_JOB}/{folder}/{run_id}/result.json",
        component_version="demo",
        status_msg=None,
        requested_at=_DEMO_AT,
        completed_at=_DEMO_AT,
        parent_run_ids=parents,
    )


class _DemoSource:
    rows = (
        _demo_row("raw-demo", "ardp-connector", "main", "1", ()),
        _demo_row("ext-demo", "ardp-extractor", "main", "2", ("raw-demo",)),
        _demo_row("sem-demo", "ardp-domain-agent", "semantic_analysis", "3", ("ext-demo",)),
    )

    def job_title(self, job_id: int) -> str:
        return "demo 보고서"

    def runs(self, job_id: int) -> Iterator[RunRow]:
        yield from self.rows


def demo() -> int:
    store = MemoryStorage()
    for row in _DemoSource.rows:
        store.put(row.output_uri or "", f"{row.run_id} 산출물".encode())
    target = Target.of(f"s3://ardp/job/{_DEMO_JOB}/7/{_DEMO_RUN}/")
    sealed = seal(target, _DemoSource(), store, version="demo", clock=lambda: _DEMO_AT)

    with tarfile.open(fileobj=io.BytesIO(store.objects[sealed.tar_uri]), mode="r:gz") as tar:
        names = tar.getnames()
        manifest = json.load(tar.extractfile(f"{target.root}/manifest.json"))
    print(f"  팩          {sealed.tar_uri}")
    print(f"  문서        {sealed.documents}건, run {sealed.runs}개")
    print("  tar 안 파일:")
    for name in names:
        print(f"    {name[len(target.root) + 1 :]}")
    print("  components:")
    for key, value in manifest["components"].items():
        print(f"    {key:12} {value}")
    return 0


def serve() -> int:
    """HTTP 서비스 기동 (`ARDP_PACKAGER_PORT`, 기본 8104)."""
    from .service import main

    main()
    return 0


if __name__ == "__main__":
    raise SystemExit(run("ardp-packager", {"doctor": doctor, "demo": demo, "serve": serve}))
```

- [ ] **Step 4: 기존 팩 코드 삭제**

```bash
git rm backend/ardp-packager/src/bundle.py backend/ardp-packager/src/codec.py backend/ardp-packager/src/contract.py
```

Run: `grep -rn "bundle\b\|codec\|contract\|BundlePackager" backend/ardp-packager/src backend/ardp-packager/tests`
Expected: 남은 참조 없음(문자열 `bundling` 은 해당하지 않는다)

- [ ] **Step 5: 통과 확인**

Run: `PYTEST backend/ardp-packager/tests`
Expected: 전부 PASS
Run: `UV_PROJECT_ENVIRONMENT="backend/ardp-packager/.venv" uv run --package ardp-packager python -m src demo` (작업 디렉토리 `backend/ardp-packager`)
Expected: `data/raw/raw-demo/result.json` 부터 `checksums.txt` 까지 7줄이 출력된다

- [ ] **Step 6: 커밋 지점 (사용자 요청 시)**

```bash
git add -A backend/ardp-packager
git commit   # 예: "refactor : 패키저 doctor · demo 재작성과 기존 팩 코드 삭제"
```

---

### Task 8: S3 통합 테스트 (SeaweedFS, 없으면 skip)

**Files:**
- Test: `backend/ardp-packager/tests/integration/test_s3_multipart.py`

**Interfaces:**
- Consumes: Task 1 `S3Storage`, Task 5 `Target` · `seal`, Task 4 conftest 의 `test_settings`, Task 3 테스트 도우미는 쓰지 않는다(통합 폴더라 import 경로가 다르다)

- [ ] **Step 1: 테스트 작성**

`backend/ardp-packager/tests/integration/test_s3_multipart.py`:

```python
"""실제 SeaweedFS 에서 멀티파트 업로드 · 취소 · 봉인 전체를 확인한다."""

from __future__ import annotations

import hashlib
import io
import os
import tarfile
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from ardp_packager.contents import RunRow
from ardp_packager.pack import Target, seal
from ardp_packager.storage import S3Storage

BUCKET = "packager-test"
AT = datetime(2026, 10, 13, tzinfo=UTC)


@pytest.fixture(scope="module")
def storage(test_settings) -> S3Storage:
    endpoint = test_settings.test_s3_endpoint
    if not endpoint:
        pytest.skip("ARDP_TEST_S3_ENDPOINT 가 없다")
    try:
        httpx.get(endpoint, timeout=3)
    except httpx.HTTPError:
        pytest.skip(f"SeaweedFS 에 접속할 수 없다: {endpoint}. .env.test 주석 참고")
    store = S3Storage(endpoint=endpoint, access_key="x", secret_key="x", region="us-east-1")
    try:
        store._client.create_bucket(Bucket=BUCKET)
    except store._client.exceptions.BucketAlreadyOwnedByYou:
        pass
    return store


def _row(run_id: str, component: str, module: str, uri: str, parents: tuple[str, ...]) -> RunRow:
    return RunRow(run_id, component, module, "COMPLETED", 1, "/upload/a.pdf", uri, "t", None, AT, AT, parents)


class _Source:
    def __init__(self, rows: list[RunRow]) -> None:
        self.rows = rows

    def job_title(self, job_id: int) -> str:
        return "s3 통합"

    def runs(self, job_id: int) -> Iterator[RunRow]:
        yield from self.rows


def test_abort_leaves_no_object(storage: S3Storage) -> None:
    uri = f"s3://{BUCKET}/abort/{uuid4()}.bin"
    upload_id = storage.start_multipart(uri)
    storage.upload_part(uri, upload_id, 1, os.urandom(5 * 1024 * 1024))

    storage.abort_multipart(uri, upload_id)

    assert storage.list(uri.rsplit("/", 1)[0] + "/") == []


def test_seal_uploads_a_multipart_tarball(storage: S3Storage) -> None:
    job = f"s3://{BUCKET}/job/81"
    big = os.urandom(12 * 1024 * 1024)  # 5MB 조각 3개 이상이 된다
    raw = _row("raw-1", "ardp-connector", "main", f"{job}/1/raw-1/원본 파일.pdf", ())
    ext = _row("ext-1", "ardp-extractor", "main", f"{job}/2/ext-1/document.json", ("raw-1",))
    sem = _row("sem-1", "ardp-domain-agent", "semantic_analysis", f"{job}/3/sem-1/items.jsonl", ("ext-1",))
    storage.put(raw.output_uri, big)
    storage.put(ext.output_uri, b'{"doc": 1}')
    storage.put(sem.output_uri, b'{"item": 1}\n')
    target = Target.of(f"{job}/7/{uuid4()}/")

    sealed = seal(target, _Source([raw, ext, sem]), storage, version="t", part_size=5 * 1024 * 1024)

    with closing(storage.open(sealed.tar_uri)) as body:
        blob = body.read()
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        pdf = tar.extractfile(f"{target.root}/data/raw/raw-1/원본 파일.pdf").read()
    assert hashlib.sha256(pdf).hexdigest() == hashlib.sha256(big).hexdigest()
    assert "sha256:" + hashlib.sha256(blob).hexdigest() == sealed.outputs[0]["sha256"]
```

- [ ] **Step 2: SeaweedFS 를 띄우고 실행**

```bash
wsl -d Ubuntu-24.04 -e bash -lc 'docker run -d --rm --name packager-s3-test -p 18333:8333 chrislusf/seaweedfs:3.68 server -s3 -s3.port=8333 -dir=/data'
# 다른 터미널에서 WSL 세션 유지: wsl -d Ubuntu-24.04 -e bash -c "sleep 1800"
```

Run: `PYTEST backend/ardp-packager/tests/integration/test_s3_multipart.py`
Expected: 2건 PASS (SeaweedFS 가 없으면 2건 SKIP). 끝나면 `wsl -d Ubuntu-24.04 -e docker rm -f packager-s3-test`.

주소는 `localhost` 가 아니라 `127.0.0.1` 이어야 한다. Windows 의 Python 이 `localhost` 를 IPv6 로 먼저 시도해 접속에 실패한 사례가 있다(2026-10-13 확인).

- [ ] **Step 3: 커밋 지점 (사용자 요청 시)**

```bash
git add backend/ardp-packager/tests/integration/test_s3_multipart.py
git commit   # 예: "test : 패키저 S3 멀티파트 통합 테스트 추가"
```

---

### Task 9: 계약 · 설정 · 배포 문서 갱신

**Files:**
- Modify: `contracts/component-surface.md` (§6)
- Modify: `contracts/interface.md` (§3 표 아래, OR-IF-009 절의 미정 문장)
- Modify: `backend/ardp-app-orchestrator/docs/schema.md` (끝에 절 추가)
- Modify: `.env.example` (`[packager]` 절 설명)
- Modify: `docker-compose.yml` (packager 서비스 주석)
- Modify: `build/Dockerfile.packager` (머리 주석)
- Modify: `Makefile` (`test-packager` 설명)

**Interfaces:** 없음 (문서만)

- [ ] **Step 1: 테스트 실행 방법**

로컬 통합 테스트를 띄우고 실행하는 방법은 별도 문서를 두지 않고 `backend/ardp-packager/.env.test` 의 주석(Task 4)에 적는다.

- [ ] **Step 2: 계약 문서 갱신**

`contracts/component-surface.md` §6 의 첫 줄

```
- DB 를 열지 않는다. `orc_*` · `con_*` 표를 읽지 않는다 — 계보가 필요하면 `GET /jobs/{job_id}/lineage/…`
  (OR-IF-014) 를 HTTP 로 읽는다 (packager 가 그렇게 한다).
```

를 아래로 바꾼다.

```
- DB 를 열지 않는다. `orc_*` · `con_*` 테이블을 읽지 않는다. 계보가 필요하면 `GET /jobs/{job_id}/lineage/…`
  (OR-IF-014) 를 HTTP 로 읽는다.
- 예외는 `ardp-packager` 다. 봉인 대상이 수만 건이라 계보 API 의 상한을 넘으므로 `ardp.orc_job` ·
  `orc_run` · `orc_component_module` · `orc_component` · `orc_run_edge` 를 읽기 전용으로 직접 조회한다
  (`docs/superpowers/specs/2026-10-13-packager-bundling-design.md` §3). 읽는 컬럼은
  `backend/ardp-packager/src/db.py` 의 `REQUIRED_COLUMNS` 이고, 패키저 `doctor` 가 그 존재를 확인한다.
```

`contracts/interface.md` 의 OR-IF-008 · OR-IF-009 절 끝 문장

```
패키저의 publishing 은 같은 목적지에 같은 이름의 팩을 **덮어써야** 복원이 성립한다 — 그것은
패키저의 계약이지 오케스트레이터가 확인하는 것이 아니다. **미정: 패키저 쪽 명세.**
```

바로 아래에 다음 절을 추가한다.

```markdown
### 패키저 봉인 산출물 (2026-10-13)

bundling 은 run 경로에 아래 4개 파일을 쓴다. 콜백 `output_uri` 는 tar.gz 이고, publishing 의
`input_uri` 가 된다.

| 파일 | 내용 |
|---|---|
| `{job_id}_{run_id}.tar.gz` | 팩 본체. semantic 까지 성공한 문서의 raw · extract · semantic 파일과 메타 파일 3개 |
| `manifest.json` | `dataset_id`(=job_id) · `dataset_name` · `version`(=bundling run_id) · `components` · `files[]` |
| `checksums.txt` | `sha256sum -c` 형식 |
| `metadata/lineage.jsonl` | Job 의 모든 run 한 줄씩. `packaged` 가 팩 포함 여부 |

상세 규격은 `docs/superpowers/specs/2026-10-13-packager-bundling-design.md` §2 다.
```

- [ ] **Step 3: 오케스트레이터 schema 문서에 패키저 의존 추가**

`backend/ardp-app-orchestrator/docs/schema.md` 끝에 추가한다.

```markdown
## 이 테이블을 직접 읽는 다른 컴포넌트

| 컴포넌트 | 테이블 · 컬럼 | 정본 |
|---|---|---|
| `ardp-connector` | `orc_job_connection` | 커넥터 `repositories/collect_runs.py` |
| `ardp-packager` | `orc_job(job_id, title)` · `orc_run(run_id, attempt_seq, job_id, module_id, status, input_uri, output_uri, component_version, status_msg, requested_at, completed_at)` · `orc_component_module(module_id, component_id, module_nm)` · `orc_component(component_id, component_nm)` · `orc_run_edge(parent_run_id, child_run_id, child_attempt_seq)` | 패키저 `src/db.py` 의 `REQUIRED_COLUMNS` |

위 컬럼의 이름이나 테이블 이름을 바꾸면 해당 컴포넌트도 같은 배포에서 함께 고친다.
패키저의 로컬 통합 테스트(`backend/ardp-packager/tests/integration`, 실행 방법은 `.env.test` 주석)가 이 DDL 로 테이블을 만들어 확인한다.
```

- [ ] **Step 4: 설정 · 배포 주석 갱신**

`.env.example` 의 `[packager]` 절에서

```
#   계보는 ARDP_ORCHESTRATOR_CALLBACK_URL([orchestrator] 절)로, 산출물은 ARDP_S3_*([접속 정보] 절)로 읽는다.
```

를 아래로 바꾼다.

```
#   봉인 대상은 ARDP_PG_DSN 으로 오케스트레이터 테이블을 읽기 전용으로 조회하고, 산출물은 ARDP_S3_*([접속 정보] 절)로 읽는다.
```

`docker-compose.yml` 의 packager 서비스 주석

```
  # 봉인은 orchestrator-api 의 계보 API 를 읽고(ARDP_ORCHESTRATOR_CALLBACK_URL),
  # 산출물은 S3 에서 직접 읽어(ARDP_S3_*) output_uri 밑에 팩을 놓는다. 표는 없다 — migrate 없음.
```

를 아래로 바꾼다.

```
  # 봉인 대상은 오케스트레이터 테이블을 읽기 전용으로 조회하고(ARDP_PG_DSN), 산출물은 S3 에서
  # 읽어(ARDP_S3_*) output_uri 밑에 tar.gz 를 올린다. 자기 테이블은 없으므로 migrate 도 없다.
```

`build/Dockerfile.packager` 머리 주석의

```
# 2026-09-15 라이브러리에서 서비스로. 봉인은 오케스트레이터의 계보 API(OR-IF-014)를
# 읽어 하고, 산출물은 S3 게이트웨이에서 직접 읽는다 — DB 를 보지 않는다 (규칙 1).
```

를 아래로 바꾼다.

```
# 2026-09-15 라이브러리에서 서비스로 전환했다. 2026-10-13 부터 봉인 대상은 오케스트레이터
# 테이블을 읽기 전용으로 조회하고, 산출물은 S3 게이트웨이에서 직접 읽는다.
```

`Makefile` 의

```
test-packager:  ## 계보 → 팩 봉인 · 서비스 표면 (DB · S3 · HTTP 없이) — 자기 환경에서
```

를 아래로 바꾼다.

```
test-packager:  ## 팩 봉인 · 서비스 API. 통합 테스트는 DB · S3 가 없으면 skip — 자기 환경에서
```

- [ ] **Step 5: 확인**

Run: `uv run pytest tests/architecture -q` (루트)
Expected: 이번 변경으로 새로 실패하는 테스트가 없다. `main` 에서 이미 실패하던 테스트가 있으면 `git stash` 로 변경 전 상태에서 같은 명령을 돌려 목록을 비교한다.

- [ ] **Step 6: 커밋 지점 (사용자 요청 시)**

```bash
git add contracts/component-surface.md contracts/interface.md backend/ardp-app-orchestrator/docs/schema.md .env.example docker-compose.yml build/Dockerfile.packager Makefile
git commit   # 예: "docs : 패키저 봉인 산출물과 DB 직접 조회 계약 반영"
```

---

### Task 10: 전체 검증

**Files:** 없음

- [ ] **Step 1: 린트 · 형식**

Run (루트):
```bash
uv run ruff check backend/ardp-packager
uv run ruff format --check backend/ardp-packager
```
Expected: 오류 없음. 형식 차이가 있으면 `uv run ruff format backend/ardp-packager` 후 다시 확인한다.

- [ ] **Step 2: 단위 테스트**

Run: `make test-packager`
Expected: 단위 테스트 전부 PASS, 통합 테스트는 환경에 따라 PASS 또는 SKIP

- [ ] **Step 3: 로컬 통합 테스트**

Task 4 · Task 8 의 방법으로 DB 와 SeaweedFS 를 띄우고 실행한다.

Run: `UV_PROJECT_ENVIRONMENT="backend/ardp-packager/.venv" uv run --package ardp-packager --with pytest pytest backend/ardp-packager/tests/integration -q`
Expected: 7건 PASS (SKIP 0건)

- [ ] **Step 4: 아키텍처 검사**

Run: `uv run pytest tests/architecture -q`
Expected: Task 9 Step 5 와 같은 결과

- [ ] **Step 5: 개발서버 확인 (사용자와 함께, 배포 승인 후)**

1. 패키저 이미지를 다시 빌드하고 기동한다. 의존성(psycopg)이 바뀌었으므로 재시작만으로는 부족하다.
2. 컨테이너 안에서 `python -m src doctor` 가 모두 `ok` 인지 확인한다.
3. Job 하나를 끝까지 실행한다. bundling run 이 `COMPLETED` 이고 `output_uri` 가 tar.gz 인지 확인한다.
4. tar.gz 를 받아 풀고 `sha256sum -c checksums.txt` 가 모두 `OK` 인지 확인한다.
5. 4GB 를 넘는 Job 이 있으면 한 번 실행해 업로드 완료와 압축 해제를 확인한다.

- [ ] **Step 6: 브랜치 마무리 (사용자 요청 시)**

`superpowers:finishing-a-development-branch` 를 따른다. push · PR 은 사용자가 요청할 때만 한다.

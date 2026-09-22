# ardp-connector Jira 수집 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 커넥터가 Jira 이슈 하나를 받아 `issue.md` 와 첨부와 `raw/issue.json` 으로 스토리지에 놓고, 계약의 LINEAGE_INFO 규격으로 콜백한다.

**Architecture:** run 하나가 파일 하나라는 전제를 깬다. `Session.copy_to(source_path, sink)` 를 `copy_all(source_path, open_sink)` 로 바꿔 드라이버가 이름을 주면서 쓸 자리를 여러 번 연다. 팩토리는 전송 계층이 갖고 있어서 드라이버는 스토리지를 계속 모른다. 파일 목록은 `con_collect_runs.outputs` 에 저장하고, 나중에 도는 보고 루프가 그것을 읽어 콜백에 싣는다.

**Tech Stack:** Python 3.11, httpx, asyncpg, boto3, markdownify, pytest, pytest-asyncio, uv

**Spec:** [docs/superpowers/specs/2026-09-21-connector-jira-collect-design.md](../specs/2026-09-21-connector-jira-collect-design.md)

## Global Constraints

- **브랜치는 `feat/connector-jira-collect` 다.** 이미 이 브랜치에 설계서 커밋 1개가 있다. 그 위에 이어서 쌓는다. `main` 에 직접 커밋하지 않는다.
- **커밋 직전에 `commit-style` 스킬을 호출한다.** 제목 한 줄에 한 가지만 적고 본문은 명사형 불릿이다. `Co-Authored-By` 꼬리말을 넣지 않는다.
- **한국어 산문 문체.** 주석·docstring·커밋 메시지에 강조 기호 `«»` `「」` 와 줄표 `—` 를 쓰지 않는다. 서술어로 끝나는 완결된 문장으로 쓴다. 종결어미는 API 문서와 라우트 docstring 이 `~합니다`, 구현 주석과 테스트가 `~한다` 다. 커넥터는 `tests/architecture/test_rules.py` 가 강조 기호를 기계로 잡으므로 커밋 전에 그 테스트를 돌린다.
- **주석과 docstring 은 1~3줄이다.** 긴 근거는 설계서의 절 번호를 가리킨다.
- **커넥터 안의 import 는 `from src.xxx import` 절대경로다.** 이 컴포넌트는 워크스페이스 밖이라 상대경로 규칙의 적용 시점이 따로다. `registry.py` 를 비롯한 기존 코드가 전부 이 모양이므로 맞춘다.
- **설정의 출처는 루트 `.env` 하나다.** `os.environ` 과 `os.getenv` 를 쓰지 않는다. 새 키를 더하면 `.env.example` 에도 적는다.
- **값이 하나뿐인 설정을 만들지 않는다.** 첨부 건너뛰기 기준(10MB, 확장자 6개)은 상수로 둔다. 필요해지면 그때 `.env` 로 올린다 (설계서 6.5).
- **`uv run` 은 `--no-sync` 로 돈다.** 설치는 `uv sync --extra dev` 로 한 번만 하고, 그러지 않으면 `uv` 가 extra 를 제거한다.
- **통합 테스트 DB 는 전용 DB 다.** `127.0.0.1:55433` 이고 WSL 도커로만 띄운다. Windows PATH 의 `docker` 는 Rancher Desktop 이라 죽는다.
- **드라이버는 스토리지도 파일시스템도 모른다.** 드라이버가 받는 것은 `write` 를 가진 객체뿐이다. 이 규율이 깨지면 진행 갱신(`_note_progress`)이 죽어서 `requeue_stale` 이 진행 중인 run 을 회수하고 같은 이슈를 두 워커가 수집한다 (설계서 4절).
- **최상위 `size_bytes` 를 콜백에서 빼지 않는다.** 오케스트레이터의 `api.size_of()` 가 그 키를 읽는다. 빼면 FTP 와 PostgreSQL 의 기존 run 까지 화면의 크기 칸이 빈다 (설계서 5.3).

---

## File Structure

| 파일 | 책임 | 작업 |
|---|---|---|
| `src/drivers/base.py` | `Sink` · `SinkFactory` · `Session.copy_all` 프로토콜 | 수정 (Task 1) |
| `src/drivers/ftp.py` | `FtpSession.copy_all` | 수정 (Task 1) |
| `src/drivers/postgres.py` | `PostgresSession.copy_all` | 수정 (Task 1) |
| `src/services/collect.py` | 팩토리 구현 · `transfer_one` · `callback_payload` | 수정 (Task 1, Task 2) |
| `schema/008_collect_run_outputs.sql` | `outputs` 컬럼 1개와 주석 | 생성 (Task 2) |
| `src/domain.py` | `RunReport.outputs` | 수정 (Task 2) |
| `src/repositories/collect_runs.py` | `outputs` 저장과 조회 | 수정 (Task 2) |
| `src/drivers/jira/__init__.py` | `JiraDriver` · `JiraConfig` 재수출 | 생성 (Task 3) |
| `src/drivers/jira/config.py` | `JiraConnectConfig` · `JiraConfig` · `base_url_of` · `jql_of` · `PROJECT_KEY` | 생성 (Task 3) |
| `src/drivers/jira/driver.py` | `JiraDriver` | 생성 (Task 3) |
| `src/drivers/jira/render.py` | HTML 을 Markdown 으로 | 생성 (Task 4) |
| `src/drivers/jira/files.py` | 첨부 분류와 파일 이름 안전화 | 생성 (Task 5) |
| `src/drivers/jira/session.py` | `JiraSession.copy_all` | 생성 (Task 6) |
| `pyproject.toml` · `uv.lock` | `markdownify` 의존성 | 수정 (Task 4) |

Task 1 이 프로토콜을 바꾸고, Task 2 가 그 결과를 저장해 콜백에 싣고, Task 3 이 Jira 드라이버를 패키지로 나누고, Task 4~5 가 순수 함수를 이식하고, Task 6 이 그것들을 조립한다.

Task 1~2 는 Jira 없이도 가치가 있다. FTP 와 PostgreSQL 의 콜백이 계약 규격으로 바뀐다. Task 3 은 동작을 하나도 바꾸지 않는다. 그래서 여기까지는 언제든 멈출 수 있다.

---

## Task 0: 브랜치와 환경 준비

**Files:** 없음

- [ ] **Step 1: 브랜치를 확인한다**

```bash
cd /d/workspace_py/AIRDP
git branch --show-current
git log --oneline -3
```

Expected: `feat/connector-jira-collect` 이고 최근 커밋에 설계서 추가가 보인다. 다른 브랜치면 `git checkout feat/connector-jira-collect` 한다.

- [ ] **Step 2: 통합 테스트 DB 를 띄운다**

```bash
wsl -d Ubuntu-24.04 -e bash -lc "cd /mnt/d/workspace_py/AIRDP/backend/ardp-connector && docker compose up -d postgres"
wsl -d Ubuntu-24.04 -e bash -lc "docker ps --format '{{.Names}}\t{{.Ports}}' | grep 55433"
```

Expected: `0.0.0.0:55433->5432/tcp` 를 가진 컨테이너 1개가 보인다.

> 이 WSL 세션을 붙잡아 두지 않으면 테스트 도중 컨테이너가 죽는다. 죽으면 같은 명령으로 다시 띄운다.

- [ ] **Step 3: 의존성을 설치하고 기준선을 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv sync --extra dev
uv run --no-sync --extra dev pytest -q
```

Expected: 전부 통과한다. 여기서 이미 실패하는 것이 있으면 이 작업과 무관하므로 목록을 적어 두고 넘어간다. 마지막에 다시 비교한다.

---

## Task 1: `copy_to` 를 `copy_all` 로 바꾼다

**Files:**
- Modify: `src/drivers/base.py` (`Sink` 아래에 `SinkFactory` 추가, `Session.copy_to` 를 `copy_all` 로)
- Modify: `src/drivers/ftp.py` (`FtpSession`)
- Modify: `src/drivers/postgres.py` (`PostgresSession`)
- Modify: `src/services/collect.py` (`transfer_one`, `CollectRunner._drain`)
- Test: `tests/integration/test_transfer.py`, `tests/integration/test_ftp_session.py`, `tests/integration/test_postgres_session.py`, `tests/unit/test_drivers.py`

**Interfaces:**
- Produces:
  - `src.drivers.base.SinkFactory` — `__call__(name: str, *, role: str = "artifact") -> AbstractContextManager[Sink]`
  - `src.drivers.base.Session.copy_all(source_path: str, open_sink: SinkFactory) -> None`
  - `src.services.collect.Output` — `NamedTuple(uri: str, name: str, bytes: int, sha256: str, role: str)`
  - `src.services.collect.transfer_one(...) -> tuple[list[Output], str]` — 산출물 목록과 원본 해시
- Task 2 가 `Output` 목록을 DB 에 저장하고 콜백에 싣는다. Task 6 의 `JiraSession` 이 `copy_all` 을 구현한다.

- [ ] **Step 1: 프로토콜을 고친다**

`src/drivers/base.py` 에서 `Sink` 는 그대로 두고, 그 아래에 팩토리를 더한다.

```python
class SinkFactory(Protocol):
    """이름을 주면 그 이름으로 쓸 자리를 연다. 드라이버는 그 자리가 어디인지 모른다.

    `role` 은 `primary` 아니면 `artifact` 다. 계약이 정한 대표 산출물 하나가
    `primary` 이고 나머지가 `artifact` 다 (설계서 3절).
    """

    def __call__(
        self, name: str, *, role: str = "artifact"
    ) -> AbstractAsyncContextManager[Sink]: ...
```

`Session` 의 `copy_to` 를 통째로 아래로 바꾼다.

```python
    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> None:
        """항목 하나를 파일 여럿으로 내보낸다. **스토리지를 모른다.**

        `name` 은 `output_uri` 프리픽스 밑의 상대 경로이고 슬래시를 포함할 수 있다.
        대표 산출물 하나를 `role="primary"` 로 연다. 나머지는 기본값이다.

        **끌어오지 않고 밀어내는 이유는 설계문서 0002 7장에 있다.**
        `asyncpg` 의 COPY 가 밀어내는 API 라서, 반복자로 뒤집으면 큐와
        생산자 태스크와 예외 전달 배관이 붙는다.
        """
        ...
```

import 에 `from contextlib import AbstractAsyncContextManager, AbstractContextManager` 를 맞춘다.

- [ ] **Step 2: 두 드라이버를 옮긴다**

`src/drivers/ftp.py` 의 `FtpSession` 에서 `copy_to` 를 아래로 바꾼다. `_copy_blocking` 은 손대지 않는다.

```python
    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> None:
        """파일 하나를 원본 이름 그대로 낸다. 팩토리를 한 번만 부른다."""
        async with open_sink(source_path.rstrip("/").rsplit("/", 1)[-1], role="primary") as sink:
            try:
                await asyncio.to_thread(self._copy_blocking, source_path, sink)
            except Exception as exc:  # noqa: BLE001 (sink.write 가 ftplib 예외가 아닌 것도 낼 수 있다)
                raise CollectFailure(collect_error_of(exc), str(exc)) from exc
```

`src/drivers/postgres.py` 의 `PostgresSession` 도 같은 모양으로 바꾼다. 본문(죽은 세션 가드부터 COPY 까지)은 그대로 두고 팩토리로 한 겹 감싼다.

```python
    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> None:
        """테이블 하나를 CSV 로 낸다. 팩토리를 한 번만 부른다."""
        async with open_sink(f"{source_path}.csv", role="primary") as sink:
            await self._copy_one(source_path, sink)
```

기존 `copy_to` 의 본문 전체를 `async def _copy_one(self, source_path: str, sink: Sink) -> None:` 로 이름만 바꿔 남긴다. docstring 도 그대로 둔다.

> 이름을 드라이버 안에서 정하게 되므로 `Driver.output_name` 은 이제 `_drain` 이 부르지 않는다. **그래도 `output_name` 을 지우지 않는다.** `run.output_prefix` 를 쓰는 다른 자리가 있는지 확인하지 않았고, 이 작업의 범위가 아니다. 쓰이지 않게 된 것만 확인하고 Task 6 이 끝난 뒤 별도로 판단한다.

- [ ] **Step 3: 실패하는 검사를 쓴다**

`tests/integration/test_transfer.py` 에 붙인다. 기존 검사는 그대로 두고, `transfer_one` 의 새 반환값을 보는 것을 더한다.

```python
async def test_transfer_reports_one_primary_output(tmp_path: Path) -> None:
    """파일 하나짜리 원천도 목록으로 답한다. 목록의 유일한 항목이 primary 다."""

    class _OneFile:
        async def copy_all(self, source_path, open_sink):
            with open_sink("a.pdf", role="primary") as sink:
                sink.write(b"hello")

    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")

        outputs, source_hash = await transfer_one(
            _OneFile(),
            _store(),
            _item("s3://ardp/jobs/8/"),
            output_prefix="s3://ardp/jobs/8/",
            temp_dir=_work_dir(tmp_path),
        )

    assert [(o.name, o.role, o.bytes) for o in outputs] == [("a.pdf", "primary", 5)]
    assert outputs[0].uri == "s3://ardp/jobs/8/a.pdf"
    assert source_hash == "sha256:" + hashlib.sha256(b"hello").hexdigest()
```

> 이 파일은 맨 위에 `pytestmark = pytest.mark.asyncio` 가 있어서 데코레이터를 따로 붙이지 않는다. `_store()` · `_item()` · `_work_dir()` 는 이미 이 파일에 있는 헬퍼다.

- [ ] **Step 4: 실패를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest tests/integration/test_transfer.py -q
```

Expected: FAIL. `transfer_one()` 이 `output_uri` 를 요구하는데 `output_prefix` 를 줬거나, 반환값이 튜플 2개라 언패킹이 안 맞는다.

- [ ] **Step 5: `transfer_one` 을 고친다**

`src/services/collect.py` 에서 `transfer_one` 을 아래로 바꾼다. `_Hashing` 과 `_of_upload_exception` 과 `_of_temp_file_exception` 은 손대지 않는다.

```python
class Output(NamedTuple):
    """놓은 파일 하나. 계약 LINEAGE_INFO 의 `outputs[]` 한 줄이 이 모양이다."""

    uri: str
    name: str
    bytes: int
    sha256: str
    role: str


async def transfer_one(
    session: Session,
    store: ObjectStore,
    run: CollectRun,
    *,
    output_prefix: str,
    temp_dir: Path,
    on_progress: Callable[[], None] | None = None,
) -> tuple[list[Output], str]:
    """run 하나를 원천에서 스토리지로 옮긴다. 놓은 파일 목록과 원본 해시를 돌려준다.

    드라이버가 이름을 주면서 팩토리를 부를 때마다 임시 파일이 하나 열린다.
    해시와 크기는 쓰는 동안 센다. 임시 파일을 거치는 이유는 어느 단계에서
    실패했는지가 분명해지고 멀티파트 업로드를 라이브러리가 처리하기 때문이다
    (설계문서 0002 7장).

    **원본 해시는 `primary` 의 해시다.** 커넥터가 원천에서 읽은 바이트를 그대로
    옮기는 것이 그 파일이기 때문이다. Jira 는 `issue.md` 가 조립물이라 이 값이
    원본 바이트의 해시가 아니지만, 계약이 요구하는 것은 1단계가 무엇을 냈는지의
    지문이고 재현 비교의 기준도 그것이다.
    """
    made: list[Output] = []

    @contextlib.asynccontextmanager
    async def open_sink(name: str, *, role: str = "artifact") -> AsyncIterator[Sink]:
        tmp = temp_dir / f"collect-{run.run_id}-{uuid4().hex[:8]}.tmp"
        try:
            try:
                with tmp.open("wb") as fh:
                    sink = _Hashing(fh, on_progress)
                    yield sink
            except OSError as exc:
                raise CollectFailure(_of_temp_file_exception(exc), str(exc)) from exc
            uri = output_prefix + name
            try:
                await store.upload(tmp, uri)
            except Exception as exc:  # noqa: BLE001 (boto3 예외를 우리 분류로 감싼다)
                raise CollectFailure(_of_upload_exception(exc), str(exc)) from exc
            made.append(
                Output(uri, name, sink.size, f"sha256:{sink.hexdigest()}", role)
            )
        finally:
            tmp.unlink(missing_ok=True)

    await session.copy_all(run.source_path, open_sink)
    primary = next((o for o in made if o.role == "primary"), None)
    if primary is None:
        raise CollectFailure(
            CollectErrorCode.UNKNOWN, "드라이버가 primary 산출물을 내지 않았다"
        )
    return made, primary.sha256
```

동기 컨텍스트 매니저 안에서 `await store.upload(...)` 를 부를 수 없으므로 `ObjectStore` 에 동기 진입점을 하나 더한다. `src/storage.py` 의 `upload` 가 이미 `asyncio.to_thread` 로 감싼 것을 부르고 있으므로, 그 안쪽을 `upload_sync` 로 꺼내고 `upload` 는 그것을 감싸게 한다.

```python
    def upload_sync(self, local_path: Path, output_uri: str) -> None:
        """blocking 업로드입니다. sink 팩토리가 동기 컨텍스트에서 부릅니다.

        upload_fileobj 가 큰 파일을 알아서 멀티파트로 나눠 올립니다.
        """
        bucket, key = parse_s3_uri(output_uri)
        with local_path.open("rb") as fh:
            self._ensure_client().upload_fileobj(fh, bucket, key)

    async def upload(self, local_path: Path, output_uri: str) -> None:
        """파일 하나를 올립니다. 이벤트 루프를 막지 않게 스레드로 보냅니다."""
        await asyncio.to_thread(self.upload_sync, local_path, output_uri)
```

바꾸는 것은 동기와 비동기의 경계뿐이다. `parse_s3_uri` 와 `upload_fileobj` 는 지금 `upload` 안에 있는 것을 그대로 옮긴다.

import 에 `from collections.abc import Callable, Iterator` 와 `from typing import IO, NamedTuple` 을 맞춘다. `contextlib` 은 이미 import 돼 있다.

- [ ] **Step 6: `_drain` 을 맞춘다**

`src/services/collect.py` 의 `CollectRunner._drain` 에서 `output_uri` 를 만들던 줄과 `transfer_one` 호출과 `mark_succeeded` 호출을 아래로 바꾼다.

```python
            # 산출물 이름은 드라이버가 정한다. 유형별 분기는 드라이버 안에서 끝난다.
            output_prefix = run.output_prefix
            # 첫 청크가 오기 전에도 살아 있는 것으로 봐야 한다. 큰 파일은 첫 바이트까지
            # 시간이 걸리고, 그 사이에 회수되면 두 번 옮긴다.
            self._progress[run.run_id] = time.monotonic()
            try:
                outputs, source_hash = await transfer_one(
                    session,
                    self._store,
                    run,
                    output_prefix=output_prefix,
                    temp_dir=self._temp_dir,
                    on_progress=partial(self._note_progress, run.run_id),
                )
```

`else:` 절의 `mark_succeeded` 는 이 Task 에서 아직 `outputs` 를 넘기지 않는다. 대표 하나로 기존 컬럼을 채운다.

```python
            else:
                primary = next(o for o in outputs if o.role == "primary")
                await self._repository.mark_succeeded(
                    run.run_id,
                    output_uri=primary.uri,
                    size_bytes=sum(o.bytes for o in outputs),
                    source_hash=source_hash,
                )
```

`driver` 인자가 `_drain` 에서 더 쓰이지 않으면 시그니처에서 빼지 말고 그대로 둔다. 호출하는 쪽을 같이 고쳐야 하고 그것은 이 Task 의 범위 밖이다.

- [ ] **Step 7: 기존 검사를 새 이름으로 맞춘다**

`tests/integration/test_ftp_session.py` · `tests/integration/test_postgres_session.py` · `tests/unit/test_drivers.py` 에서 `copy_to(` 를 부르는 자리를 찾는다.

`tests/integration/test_transfer.py` 의 기존 검사 7개도 같이 고친다. `transfer_one(..., output_uri=item.output_prefix, ...)` 를 `output_prefix=...` 로 바꾸고, **프리픽스가 슬래시로 끝나게 한다.** `_item()` 의 기본값이 `s3://ardp/jobs/8/a.csv` 인데 이제 이름은 드라이버가 붙이므로 `s3://ardp/jobs/8/` 이어야 한다. FTP 드라이버가 `/a.csv` 에서 `a.csv` 를 만들어 붙이므로 올라가는 키는 `jobs/8/a.csv` 로 지금과 같다. 반환값 언패킹도 `size, digest` 에서 `outputs, source_hash` 로 바꾼다.

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
grep -rn "copy_to" tests/ src/
```

검사가 직접 `sink` 를 만들어 넘기던 곳은 팩토리로 감싼다. 아래 헬퍼를 각 파일 위쪽에 두고 쓴다.

```python
@contextlib.contextmanager
def _collecting(made: list[tuple[str, str, bytes]]):
    """검사용 팩토리. 드라이버가 연 이름과 role 과 쓴 바이트를 모은다."""

    def open_sink(name: str, *, role: str = "artifact"):
        @contextlib.asynccontextmanager
        async def one():
            buffer = io.BytesIO()
            yield buffer
            made.append((name, role, buffer.getvalue()))

        return one()

    yield open_sink
```

- [ ] **Step 8: 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest -q
```

Expected: PASS. FTP 와 PostgreSQL 의 기존 전송 검사가 전부 통과한다. 이것이 프로토콜 전환의 안전망이다.

- [ ] **Step 9: 커밋한다**

`commit-style` 스킬을 호출한 다음 커밋한다.

```bash
cd /d/workspace_py/AIRDP
git add backend/ardp-connector/src backend/ardp-connector/tests
git commit
```

---

## Task 2: `outputs` 저장과 LINEAGE_INFO 콜백

**Files:**
- Create: `backend/ardp-connector/schema/008_collect_run_outputs.sql`
- Modify: `src/domain.py` (`RunReport`)
- Modify: `src/repositories/collect_runs.py` (`mark_succeeded`, `unreported` 의 SELECT, 행 매핑)
- Modify: `src/services/collect.py` (`callback_payload`, `_drain` 의 `mark_succeeded` 호출)
- Test: `tests/integration/test_collect_runs_repository.py`, `tests/integration/test_collect_report.py`

**Interfaces:**
- Consumes: Task 1 의 `Output` NamedTuple
- Produces: `ardp.con_collect_runs.outputs` (jsonb), `RunReport.outputs: list[dict] | None`, 계약 규격의 `status_msg`

- [ ] **Step 1: 실패하는 검사를 쓴다**

`tests/integration/test_collect_report.py` 에 붙인다.

```python
def test_the_callback_carries_lineage_info() -> None:
    """성공 콜백의 status_msg 는 계약의 LINEAGE_INFO 다 (설계서 5.2)."""
    report = RunReport(
        run_id="r1",
        callback_url="http://orchestrator.test:3071/callback/r1?t=x",
        state=ItemStatus.SUCCEEDED,
        output_uri="s3://ardp/job/7/ardp-connector/r1/issue.md",
        size_bytes=226304,
        source_hash="sha256:aa",
        error_code=None,
        error=None,
        source_path="XM-1452",
        started_at=datetime(2026, 9, 21, 14, 0, tzinfo=UTC),
        finished_at=datetime(2026, 9, 21, 14, 2, tzinfo=UTC),
        outputs=[
            {
                "uri": "s3://ardp/job/7/ardp-connector/r1/issue.md",
                "name": "issue.md",
                "bytes": 4812,
                "sha256": "sha256:aa",
                "role": "primary",
            },
            {
                "uri": "s3://ardp/job/7/ardp-connector/r1/files/shot.png",
                "name": "files/shot.png",
                "bytes": 221492,
                "sha256": "sha256:bb",
                "role": "artifact",
            },
        ],
    )

    payload = callback_payload(report, "0.1.0")
    info = json.loads(payload["status_msg"])

    assert payload["output_uri"] == info["outputs"][0]["uri"], "최상위와 primary 가 다르다"
    assert [o["role"] for o in info["outputs"]] == ["primary", "artifact"]
    assert info["inputs"] == [{"uri": "XM-1452"}], "모르는 것을 채웠다"
    assert [s["name"] for s in info["steps"]] == ["collect"]
    assert info["steps"][0]["outputs"] == ["issue.md", "files/shot.png"]
    assert info["source_hash"] == "sha256:aa"
    assert info["size_bytes"] == 226304, "오케스트레이터의 size_of 가 읽는 키다 (설계서 5.3)"


def test_a_run_without_outputs_still_reports() -> None:
    """008 이전에 끝난 run 이다. outputs 가 없어도 콜백이 나가야 한다."""
    report = RunReport(
        run_id="r2",
        callback_url="http://orchestrator.test:3071/callback/r2?t=x",
        state=ItemStatus.SUCCEEDED,
        output_uri="s3://ardp/job/7/ardp-connector/r2/a.pdf",
        size_bytes=10,
        source_hash="sha256:cc",
        error_code=None,
        error=None,
        source_path="/upload/a.pdf",
        started_at=None,
        finished_at=None,
        outputs=None,
    )

    info = json.loads(callback_payload(report, "0.1.0")["status_msg"])
    assert info["outputs"] == [
        {
            "uri": "s3://ardp/job/7/ardp-connector/r2/a.pdf",
            "name": "a.pdf",
            "bytes": 10,
            "sha256": "sha256:cc",
            "role": "primary",
        }
    ]
```

- [ ] **Step 2: 실패를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest tests/integration/test_collect_report.py -q -k lineage_info
```

Expected: FAIL. `RunReport.__init__() got an unexpected keyword argument 'outputs'` 다.

- [ ] **Step 3: DDL 008 을 만든다**

`backend/ardp-connector/schema/008_collect_run_outputs.sql` 을 새로 만든다.

```sql
-- 008 — con_collect_runs.outputs, run 하나가 놓은 파일 목록
--
-- run 하나가 객체 하나라는 전제를 깬다. Jira 이슈 하나가 issue.md 와 첨부 여러 개와
-- raw/issue.json 을 낸다. 계약의 LINEAGE_INFO 가 그 목록을 요구한다.
--
-- 메모리에 들고 있을 수 없어서 저장한다. 보고 루프(report_once)가 전송이 끝난
-- 뒤에 따로 돌기 때문이다.
--
-- 기존 세 컬럼의 뜻을 좁힌다. 지우지 않는다.
--   output_uri   role 이 primary 인 산출물의 주소다. 계약이 정한 대표 하나다.
--   size_bytes   outputs 의 bytes 합계다.
--   source_hash  계약의 최상위 source_hash 다.
--
-- NULL 은 008 이전에 끝난 run 이다. 보고할 때 기존 세 컬럼으로 한 줄을 만든다.
--
-- 정본 설계는 docs/superpowers/specs/2026-09-21-connector-jira-collect-design.md 다.
ALTER TABLE ardp.con_collect_runs
    ADD COLUMN IF NOT EXISTS outputs jsonb;

COMMENT ON COLUMN ardp.con_collect_runs.outputs IS
    'run 이 놓은 파일 목록이다. 파일마다 uri, name, bytes, sha256, role 을 갖는다. NULL 은 008 이전에 끝난 run 이다.';
```

- [ ] **Step 4: `RunReport` 에 필드를 더한다**

`src/domain.py` 의 `RunReport` 마지막에 넣는다.

```python
    #: 원천 안의 주소다. 계약 LINEAGE_INFO 의 `inputs[0].uri` 가 이 값이다.
    source_path: str | None = None
    #: 이 run 이 걸린 구간이다. `steps[0]` 의 두 시각이 된다.
    started_at: datetime | None = None
    finished_at: datetime | None = None
    #: run 이 놓은 파일 목록이다. `None` 은 008 이전에 끝난 run 이다 (schema/008).
    outputs: list[dict[str, object]] | None = None
```

네 칸 다 `ardp.con_collect_runs` 에 이미 있는 컬럼이다 (`schema/002_collect_runs.sql`). `datetime` import 를 맞춘다.

- [ ] **Step 5: 저장소를 고친다**

`src/repositories/collect_runs.py` 에서 세 곳을 고친다.

`_MARK_SUCCEEDED` 의 SET 절에 컬럼을 더한다.

```sql
       output_uri = $2,
       size_bytes = $3,
       source_hash = $4,
       outputs = $5::jsonb,
```

`mark_succeeded` 의 시그니처와 본문을 맞춘다.

```python
    async def mark_succeeded(
        self,
        run_id: str,
        *,
        output_uri: str,
        size_bytes: int,
        source_hash: str,
        outputs: list[dict[str, object]] | None = None,
    ) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                _MARK_SUCCEEDED,
                run_id,
                output_uri,
                size_bytes,
                source_hash,
                json.dumps(outputs) if outputs is not None else None,
            )
```

`_UNREPORTED` 의 SELECT 목록을 아래로 바꾼다. `WHERE` 와 `ORDER BY` 와 `LIMIT` 은 그대로다.

```sql
SELECT run_id, callback_url, status, output_uri, size_bytes, source_hash, error_code, error,
       source_path, started_at, finished_at, outputs
  FROM ardp.con_collect_runs
```

행을 `RunReport` 로 옮기는 자리에 네 줄을 더한다.

```python
        source_path=row["source_path"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        outputs=json.loads(row["outputs"]) if row["outputs"] else None,
```

`json` 이 이 파일에 import 돼 있지 않으면 더한다. `$5::jsonb` 를 쓰는 이유는 asyncpg 가 `jsonb` 를 문자열로 받기 때문이다.

- [ ] **Step 6: `callback_payload` 를 계약 규격으로 바꾼다**

`src/services/collect.py` 의 `callback_payload` 성공 분기를 아래로 바꾼다. 실패 분기는 손대지 않는다.

```python
def callback_payload(report: RunReport, component_version: str) -> dict[str, object]:
    """콜백 본문이다. 모양은 계약 2.2절이 정한다.

    성공이면 `status_msg` 가 LINEAGE_INFO JSON 이다. 최상위 `size_bytes` 는
    규격에 없지만 남긴다. 오케스트레이터의 `size_of()` 가 그 키를 읽고, 빼면
    기존 run 까지 화면의 크기 칸이 빈다 (설계서 5.3).
    """
    if report.state is ItemStatus.SUCCEEDED:
        outputs = report.outputs or _one_output(report)
        primary = next((o for o in outputs if o.get("role") == "primary"), outputs[0])
        return {
            "status": CALLBACK_COMPLETED,
            "status_msg": json.dumps(
                {
                    "outputs": outputs,
                    "inputs": [{"uri": report.source_path}],
                    "steps": [
                        {
                            "name": "collect",
                            "tool": f"ardp-connector/{component_version}",
                            "started_at": _moment(report.started_at),
                            "ended_at": _moment(report.finished_at),
                            "inputs": [report.source_path],
                            "outputs": [o["name"] for o in outputs],
                        }
                    ],
                    "source_hash": report.source_hash,
                    "size_bytes": report.size_bytes,
                },
                ensure_ascii=False,
            ),
            "output_uri": primary["uri"],
            "component_version": component_version,
        }
    return {
        "status": CALLBACK_FAILED,
        "status_msg": json.dumps({"error_code": report.error_code, "error": report.error}),
        "output_uri": None,
        "component_version": component_version,
    }


def _one_output(report: RunReport) -> list[dict[str, object]]:
    """008 이전에 끝난 run 을 한 줄짜리 목록으로 만든다. 값은 기존 세 컬럼에 있다."""
    uri = report.output_uri or ""
    return [
        {
            "uri": uri,
            "name": uri.rsplit("/", 1)[-1],
            "bytes": report.size_bytes,
            "sha256": report.source_hash,
            "role": "primary",
        }
    ]
```

`started_at` 과 `finished_at` 은 `datetime` 이라 그대로는 JSON 이 되지 않는다. 같은 파일에 변환 하나를 둔다.

```python
def _moment(value: datetime | None) -> str | None:
    """JSON 에 실을 수 있는 모양으로 바꾼다. 모르는 것은 `null` 로 둔다."""
    return value.isoformat() if value is not None else None
```

`steps[0]` 의 두 시각에 `_moment(report.started_at)` 과 `_moment(report.finished_at)` 을 쓴다.

- [ ] **Step 7: `_drain` 이 목록을 넘기게 한다**

Task 1 Step 6 에서 고친 `mark_succeeded` 호출에 한 줄을 더한다.

```python
                    outputs=[o._asdict() for o in outputs],
```

- [ ] **Step 8: 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest -q
```

Expected: PASS. 마이그레이션 검사(`tests/integration/test_migrate.py`)가 008 을 적용하고 통과한다.

- [ ] **Step 9: 커밋한다**

`commit-style` 스킬을 호출한 다음 커밋한다.

```bash
cd /d/workspace_py/AIRDP
git add backend/ardp-connector/schema backend/ardp-connector/src backend/ardp-connector/tests
git commit
```

---

## Task 3: `drivers/jira.py` 를 패키지로 나눈다

**Files:**
- Create: `src/drivers/jira/__init__.py`, `src/drivers/jira/config.py`, `src/drivers/jira/driver.py`
- Delete: `src/drivers/jira.py`
- Test: 없음. 기존 `tests/unit/test_jira_*.py` 4개가 그대로 통과하는 것이 검증이다

**Interfaces:**
- Produces: `src.drivers.jira.JiraDriver` · `src.drivers.jira.JiraConfig` (지금과 같은 이름, 같은 위치에서 import 된다). `registry.py` 의 `from src.drivers.jira import JiraDriver` 가 그대로 동작한다.

**이 Task 는 동작을 하나도 바꾸지 않는다.** 코드를 옮기기만 한다. 한 줄이라도 고치고 싶으면 참고 이 Task 에서는 하지 않는다. Task 6 에서 `driver.py` 를 다시 연다.

- [ ] **Step 1: 옮기기 전의 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest tests/unit/test_jira_config.py tests/unit/test_jira_driver.py tests/unit/test_jira_options.py tests/unit/test_jira_walk.py -q
```

Expected: PASS. 옮긴 뒤에 이것과 같은 결과가 나와야 한다.

- [ ] **Step 2: 폴더를 만들고 파일을 나눈다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
mkdir -p src/drivers/jira
git mv src/drivers/jira.py src/drivers/jira/driver.py
```

`src/drivers/jira/config.py` 로 아래 6개를 `driver.py` 에서 잘라 옮긴다. 이름과 본문을 바꾸지 않는다.

- `PROJECT_KEY` (정규식 상수)
- `JiraConnectConfig`
- `JiraConfig`
- `base_url_of`
- `jql_of`
- `parsed_at` 과 `item_of` (스캔 항목을 만드는 순수 함수라 설정 옆이 자리다)

`driver.py` 위쪽에 import 를 더한다.

```python
from src.drivers.jira.config import (
    PROJECT_KEY,
    JiraConfig,
    JiraConnectConfig,
    base_url_of,
    item_of,
    jql_of,
    parsed_at,
)
```

`driver.py` 에 남는 것은 `probe_code_of` · `JiraDriver` 와 그 헬퍼들이다.

- [ ] **Step 3: `__init__.py` 를 만든다**

`src/drivers/jira/__init__.py` 에 아래만 둔다.

```python
"""Jira 드라이버. 레지스트리가 보는 이름은 이 패키지의 `JiraDriver` 다."""

from __future__ import annotations

from src.drivers.jira.config import JiraConfig, JiraConnectConfig
from src.drivers.jira.driver import JiraDriver

__all__ = ["JiraConfig", "JiraConnectConfig", "JiraDriver"]
```

- [ ] **Step 4: 옮긴 뒤의 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest -q
grep -rn "from src.drivers.jira import\|drivers\.jira\." src/ tests/ | head
```

Expected: PASS. Step 1 과 같은 결과다. grep 결과에 `src.drivers.jira.jira` 같은 이중 경로가 없어야 한다.

- [ ] **Step 5: 커밋한다**

`commit-style` 스킬을 호출한 다음 커밋한다. 이 커밋은 순수 이동이라는 것을 제목에 드러낸다.

```bash
cd /d/workspace_py/AIRDP
git add backend/ardp-connector/src/drivers
git commit
```

---

## Task 4: `render.py` 이식

**Files:**
- Create: `src/drivers/jira/render.py`
- Modify: `backend/ardp-connector/pyproject.toml`, `backend/ardp-connector/uv.lock`
- Test: `tests/unit/test_jira_render.py` (생성)

**Interfaces:**
- Produces:
  - `to_markdown(html: str | None, local_paths: dict[str, str]) -> str`
  - `render_details_table(issue: dict, base_url: str = "") -> str`
  - `render_attachments(files: list[dict]) -> str`
  - `render_comments(issue: dict, local_paths: dict[str, str]) -> str`
  - `render_worklog(issue: dict) -> str`
  - `comment_pairs(issue: dict) -> list[tuple[int, dict, str]]`
- Task 6 의 `session.py` 가 이 6개로 `issue.md` 를 조립한다.

- [ ] **Step 1: 의존성을 더한다**

`backend/ardp-connector/pyproject.toml` 의 `dependencies` 에 한 줄을 더한다.

```toml
    "markdownify>=0.13",
```

같은 파일의 `[[tool.mypy.overrides]]` 의 `module` 목록에도 `"markdownify.*"` 를 더한다. mypy 가 strict 인데 `markdownify` 는 타입 스텁을 배포하지 않아서, 안 더하면 Step 5 의 mypy 검사가 import 에서 선다.

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv sync --extra dev
uv run --no-sync python -c "import markdownify; print(markdownify.__name__)"
```

Expected: `markdownify` 가 출력된다. `uv.lock` 이 바뀐다.

> **이 줄 때문에 개발서버 배포가 재시작이 아니라 재빌드다** (설계서 6.2). 배포 메모에 적어 뒀다.

- [ ] **Step 2: 원본을 복사한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
cp /d/workspace_py/jira-collector/jira_collector/render.py src/drivers/jira/render.py
```

- [ ] **Step 3: 저장소 규칙에 맞게 고친다**

복사한 파일에서 아래 4가지만 고친다. 렌더링 로직은 건드리지 않는다. 사내 JIRA 로 검증된 코드다.

1. 파일 맨 위에 `from __future__ import annotations` 를 넣고, `Optional[str]` · `Dict[str, str]` · `List[str]` · `Tuple[int, dict, str]` 을 `str | None` · `dict[str, str]` · `list[str]` · `tuple[int, dict, str]` 로 바꾼다. `typing` import 를 지운다.
2. 모듈 docstring 을 1~3줄로 새로 쓴다. 예: `"""Jira 의 렌더링 HTML 을 Markdown 으로 바꾼다. jira-collector 에서 이식했다."""`
3. 주석에 `«»` `「」` 와 줄표가 있으면 평문으로 고친다.
4. import 가 `jira_collector` 를 가리키면 지운다. 이 파일은 같은 패키지 안에서 닫힌다.

- [ ] **Step 4: 검사를 쓴다**

`tests/unit/test_jira_render.py` 를 새로 만든다. 이식이 깨지지 않았는지만 본다.

```python
"""render.py 이식 검사. 사내 JIRA 로 검증된 코드라 동작을 바꾸지 않았는지만 본다."""

from __future__ import annotations

from src.drivers.jira.render import render_attachments, to_markdown


def test_image_sources_point_at_the_files_we_placed() -> None:
    """본문의 첨부 참조가 실제로 놓은 files/ 이름을 가리킨다 (설계서 8절)."""
    html = '<p>보기</p><img src="/secure/attachment/10001/shot.png" alt="shot">'
    out = to_markdown(html, {"10001": "files/shot.png"})
    assert "files/shot.png" in out
    assert "/secure/attachment/" not in out


def test_a_skipped_attachment_keeps_its_original_url() -> None:
    """건너뛴 첨부는 표에 원본 주소로 남는다. 놓지 않은 파일을 놓았다고 적지 않는다."""
    table = render_attachments(
        [{"filename": "big.zip", "size": 1, "path": None, "url": "https://jira.test/big.zip"}]
    )
    assert "https://jira.test/big.zip" in table
```

- [ ] **Step 5: 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest tests/unit/test_jira_render.py -q
uv run --no-sync --extra dev ruff check src/drivers/jira/render.py
uv run --no-sync --extra dev mypy src/drivers/jira/render.py
```

Expected: PASS 이고 ruff 와 mypy 가 깨끗하다. 검사 2개가 실패하면 Step 3 의 타입 치환에서 뭔가 깨진 것이다. 원본과 `diff` 로 비교한다.

- [ ] **Step 6: 커밋한다**

`commit-style` 스킬을 호출한 다음 커밋한다.

```bash
cd /d/workspace_py/AIRDP
git add backend/ardp-connector/pyproject.toml backend/ardp-connector/uv.lock \
        backend/ardp-connector/src/drivers/jira/render.py \
        backend/ardp-connector/tests/unit/test_jira_render.py
git commit
```

---

## Task 5: `files.py` 와 이름 짓기 이식

**Files:**
- Create: `src/drivers/jira/files.py`
- Test: `tests/unit/test_jira_files.py` (생성)

**Interfaces:**
- Produces:
  - `Slot` — `category: str`, `comment_index: int | None`
  - `CATEGORY_IMAGE` · `CATEGORY_COMMENT` · `CATEGORY_ATTACHMENT`
  - `classify_attachments(all_ids, body_html, comment_htmls) -> dict[str, Slot]`
  - `file_records(attachments, slots, local_paths, skipped_links) -> list[dict]`
  - `safe_filename(name: str, fallback: str) -> str`
  - `place_filename(raw_name: str, attachment_id: str, taken: set[str]) -> str`
  - `should_skip(attachment: dict) -> bool`
- Task 6 의 `session.py` 가 이것들로 첨부를 분류하고 이름을 정한다.

- [ ] **Step 1: 원본을 복사하고 합친다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
cp /d/workspace_py/jira-collector/jira_collector/files.py src/drivers/jira/files.py
```

`jira-collector` 의 `storage.py` 에서 `safe_filename` 과 `place_filename` 과 그 상수(`_FORBIDDEN` · `_RESERVED`)를 이 파일 아래쪽에 붙여 넣는다. `fit_path_length` · `atomic_write_text` · `Manifest` · `write_index_csv` 는 가져오지 않는다.

- [ ] **Step 2: `place_filename` 의 시그니처를 바꾼다**

원본은 `directory: Path` 를 받아 전체 경로 길이를 맞춘다. 우리는 로컬 폴더가 아니라 S3 키에 쓰므로 그 계산이 성립하지 않는다. 디렉터리 인자를 빼고 이름 길이만 자른다.

```python
#: S3 키 한 칸의 길이 상한이다. 원본은 Windows 경로 250자를 맞췄는데 우리는
#: 폴더가 없어서 이름만 본다. 확장자를 살리려고 뒤에서 자른다.
MAX_NAME = 120


def place_filename(raw_name: str, attachment_id: str, taken: set[str]) -> str:
    """안전화하고 길이를 맞추고 충돌을 피한다. `taken` 에 등록하고 최종 이름을 돌려준다.

    첨부 ID 접두 한 번으로는 충분하지 않다. 원본 파일명이 이미 다른 ID 접두를
    가진 형태일 수 있어서, 실제로 비어 있는 이름을 찾을 때까지 센다.
    """
    base = _fit(safe_filename(raw_name, "file_" + attachment_id))

    attempt = 0
    candidate = base
    while candidate.lower() in taken:
        attempt += 1
        discriminator = attachment_id if attempt == 1 else f"{attachment_id}-{attempt}"
        following = _fit(f"{discriminator}_{base}")
        if following == candidate:
            raise ValueError(f"파일 이름 충돌을 해소하지 못했다: {base} (첨부 {attachment_id})")
        candidate = following

    taken.add(candidate.lower())
    return candidate


def _fit(name: str) -> str:
    """`MAX_NAME` 을 넘으면 확장자를 남기고 앞쪽을 자른다."""
    if len(name) <= MAX_NAME:
        return name
    stem, dot, suffix = name.rpartition(".")
    if not dot or len(suffix) > 10:
        return name[:MAX_NAME]
    return stem[: MAX_NAME - len(suffix) - 1] + "." + suffix
```

- [ ] **Step 3: 건너뛰기 판정을 상수로 옮긴다**

`jira-collector` 의 `_should_skip_download` 이 `config` 에서 값을 읽는다. 우리는 설정으로 두지 않는다 (설계서 6.5). 아래를 `files.py` 에 넣는다.

```python
#: 첨부를 내려받지 않는 기준이다. jira-collector 의 기본값을 그대로 가져왔다.
#: 값이 하나뿐인 설정을 만들지 않는다. 필요해지면 그때 .env 로 올린다 (설계서 6.5).
SKIP_LARGER_THAN = 10 * 1024 * 1024
SKIP_EXTENSIONS = frozenset({"exe", "msi", "zip", "7z", "rar", "iso"})


def should_skip(attachment: dict) -> bool:
    """크기나 확장자가 기준에 걸리면 내려받지 않는다.

    본문과 댓글에 삽입된 이미지에는 적용하지 않는다. 부르는 쪽이 순수 첨부일 때만
    부른다.
    """
    size = attachment.get("size")
    if isinstance(size, int) and size > SKIP_LARGER_THAN:
        return True
    name = attachment.get("filename") or ""
    _, _, suffix = name.rpartition(".")
    return suffix.lower() in SKIP_EXTENSIONS
```

- [ ] **Step 4: 저장소 규칙에 맞게 고친다**

Task 4 Step 3 과 같은 4가지를 이 파일에도 적용한다. 타입을 내장 제네릭으로, 모듈 docstring 을 1~3줄로, 강조 기호 제거, `jira_collector` import 제거다.

- [ ] **Step 5: 검사를 쓴다**

`tests/unit/test_jira_files.py` 를 새로 만든다.

```python
"""첨부 분류와 이름 짓기. 이름 충돌과 건너뛰기 기준을 본다 (설계서 8절)."""

from __future__ import annotations

from src.drivers.jira.files import (
    CATEGORY_ATTACHMENT,
    CATEGORY_IMAGE,
    classify_attachments,
    place_filename,
    should_skip,
)


def test_colliding_names_become_different_names() -> None:
    taken: set[str] = set()
    first = place_filename("shot.png", "10001", taken)
    second = place_filename("shot.png", "10002", taken)
    assert first != second
    assert first == "shot.png"
    assert second.endswith("shot.png") and "10002" in second


def test_a_body_image_is_not_a_plain_attachment() -> None:
    slots = classify_attachments(
        ["10001", "10002"],
        '<img src="/secure/attachment/10001/shot.png">',
        [],
    )
    assert slots["10001"].category == CATEGORY_IMAGE
    assert slots["10002"].category == CATEGORY_ATTACHMENT


def test_the_skip_rules_are_constants() -> None:
    assert should_skip({"filename": "a.zip", "size": 1})
    assert should_skip({"filename": "a.pdf", "size": 11 * 1024 * 1024})
    assert not should_skip({"filename": "a.pdf", "size": 1024})
```

- [ ] **Step 6: 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest tests/unit/test_jira_files.py -q
uv run --no-sync --extra dev ruff check src/drivers/jira/files.py
uv run --no-sync --extra dev mypy src/drivers/jira/files.py
```

Expected: PASS 이고 ruff 와 mypy 가 깨끗하다.

- [ ] **Step 7: 커밋한다**

`commit-style` 스킬을 호출한 다음 커밋한다.

```bash
cd /d/workspace_py/AIRDP
git add backend/ardp-connector/src/drivers/jira/files.py \
        backend/ardp-connector/tests/unit/test_jira_files.py
git commit
```

---

## Task 6: `JiraSession.copy_all`

**Files:**
- Create: `src/drivers/jira/session.py`
- Modify: `src/drivers/jira/driver.py` (`open_session`, `output_name`)
- Test: `tests/unit/test_jira_collect.py` (생성)

**Interfaces:**
- Consumes: Task 1 의 `SinkFactory`, Task 4 의 렌더링 6개, Task 5 의 분류와 이름 짓기
- Produces: `JiraSession` — `copy_all(source_path, open_sink)`. 이 작업의 마지막 산출물이다.

- [ ] **Step 1: 실패하는 검사를 쓴다**

`tests/unit/test_jira_collect.py` 를 새로 만든다. 사내 JIRA 는 CI 에서 닿지 않으므로 `httpx.MockTransport` 로 돈다.

```python
"""Jira 이슈 하나를 옮기는 것. 사내 JIRA 는 CI 에서 닿지 않아 MockTransport 로 돈다."""

from __future__ import annotations

import contextlib
import io
import json

import httpx
import pytest

from src.drivers.jira.config import JiraConfig
from src.errors import CollectFailure
from src.enums import CollectErrorCode

ISSUE = {
    "key": "XM-1452",
    "fields": {
        "summary": "로그인 실패 시 재시도 정책",
        "attachment": [
            {"id": "10001", "filename": "shot.png", "size": 5, "content": "/a/10001"},
            {"id": "10002", "filename": "big.zip", "size": 20 * 1024 * 1024, "content": "/a/10002"},
        ],
    },
    "renderedFields": {"description": '<img src="/secure/attachment/10001/shot.png">'},
}


def _transport(*, fail_attachment: bool = False, issue_status: int = 200):
    def handle(request: httpx.Request) -> httpx.Response:
        if "/rest/api/2/issue/" in request.url.path:
            if issue_status != 200:
                return httpx.Response(issue_status, json={"errorMessages": ["없다"]})
            return httpx.Response(200, json=ISSUE)
        if request.url.path.startswith("/a/"):
            if fail_attachment:
                return httpx.Response(500, text="boom")
            return httpx.Response(200, content=b"png!!")
        return httpx.Response(404)

    return httpx.MockTransport(handle)


@contextlib.contextmanager
def _collecting(made: list[tuple[str, str, bytes]]):
    def open_sink(name: str, *, role: str = "artifact"):
        @contextlib.asynccontextmanager
        async def one():
            buffer = io.BytesIO()
            yield buffer
            made.append((name, role, buffer.getvalue()))

        return one()

    yield open_sink


def _config() -> JiraConfig:
    return JiraConfig(host="jira.test", project="XM", username="docbot", statuses=[])


@pytest.mark.asyncio
async def test_one_issue_becomes_three_files() -> None:
    """issue.md 가 primary 다. 첨부와 raw/issue.json 은 artifact 다 (설계서 2절)."""
    from src.drivers.jira.driver import JiraDriver

    made: list[tuple[str, str, bytes]] = []
    driver = JiraDriver(transport=_transport())
    async with driver.open_session(_config(), "pw") as session:
        with _collecting(made) as open_sink:
            await session.copy_all("XM-1452", open_sink)

    names = [name for name, _, _ in made]
    assert "raw/issue.json" in names
    assert "files/shot.png" in names
    assert names[-1] == "issue.md", "issue.md 는 첨부 이름이 정해진 뒤에 써야 한다"
    assert [role for name, role, _ in made if name == "issue.md"] == ["primary"]


@pytest.mark.asyncio
async def test_a_skipped_attachment_is_not_placed() -> None:
    """20MB zip 은 놓지 않고 issue.md 에 링크로 남는다 (설계서 6.5)."""
    from src.drivers.jira.driver import JiraDriver

    made: list[tuple[str, str, bytes]] = []
    driver = JiraDriver(transport=_transport())
    async with driver.open_session(_config(), "pw") as session:
        with _collecting(made) as open_sink:
            await session.copy_all("XM-1452", open_sink)

    assert not [name for name, _, _ in made if "big.zip" in name]
    body = next(data for name, _, data in made if name == "issue.md").decode()
    assert "big.zip" in body


@pytest.mark.asyncio
async def test_the_image_link_points_at_the_file_we_placed() -> None:
    from src.drivers.jira.driver import JiraDriver

    made: list[tuple[str, str, bytes]] = []
    driver = JiraDriver(transport=_transport())
    async with driver.open_session(_config(), "pw") as session:
        with _collecting(made) as open_sink:
            await session.copy_all("XM-1452", open_sink)

    body = next(data for name, _, data in made if name == "issue.md").decode()
    assert "files/shot.png" in body
    assert "/secure/attachment/" not in body


@pytest.mark.asyncio
async def test_one_failed_attachment_fails_the_whole_issue() -> None:
    """일부만 올리고 성공이라고 하면 팩에 빠진 파일이 생기고 아무도 모른다 (설계서 7절)."""
    from src.drivers.jira.driver import JiraDriver

    driver = JiraDriver(transport=_transport(fail_attachment=True))
    with pytest.raises(CollectFailure):
        async with driver.open_session(_config(), "pw") as session:
            with _collecting([]) as open_sink:
                await session.copy_all("XM-1452", open_sink)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, CollectErrorCode.AUTH_FAILED),
        (403, CollectErrorCode.AUTH_FAILED),
        (404, CollectErrorCode.SOURCE_NOT_FOUND),
        (429, CollectErrorCode.SOURCE_BUSY),
        (503, CollectErrorCode.SOURCE_BUSY),
    ],
)
async def test_status_codes_are_classified(status: int, code: CollectErrorCode) -> None:
    from src.drivers.jira.driver import JiraDriver

    driver = JiraDriver(transport=_transport(issue_status=status))
    with pytest.raises(CollectFailure) as caught:
        async with driver.open_session(_config(), "pw") as session:
            with _collecting([]) as open_sink:
                await session.copy_all("XM-1452", open_sink)
    assert caught.value.code is code
```

> `JiraConfig` 의 필수 필드가 위와 다르면 `tests/unit/test_jira_config.py` 가 만드는 방식을 그대로 가져온다. `CollectErrorCode` 는 `src/enums.py` 에 `AUTH_FAILED` · `SOURCE_NOT_FOUND` · `SOURCE_BUSY` · `TIMEOUT` · `UNREACHABLE` · `UNKNOWN` 이 전부 있다. **새 코드를 만들지 않는다.** 만들면 재시도 집합(`RETRYABLE_ERROR_CODES`)도 같이 봐야 한다.

- [ ] **Step 2: 실패를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest tests/unit/test_jira_collect.py -q
```

Expected: FAIL. `CollectFailure: Jira 수집은 아직 구현되지 않았다` 가 나온다. 지금 `open_session` 이 그렇게 거절한다.

- [ ] **Step 3: `session.py` 를 쓴다**

`src/drivers/jira/session.py` 를 새로 만든다.

```python
"""Jira 접속 하나. 이슈를 받아 파일 여러 개로 낸다. 스토리지는 모른다."""

from __future__ import annotations

import json

import httpx

from src.drivers.base import SinkFactory
from src.drivers.jira.files import (
    CATEGORY_ATTACHMENT,
    classify_attachments,
    file_records,
    place_filename,
    should_skip,
)
from src.drivers.jira.render import (
    comment_pairs,
    render_attachments,
    render_comments,
    render_details_table,
    render_worklog,
    to_markdown,
)

#: 첨부는 메모리에 모으지 않는다. 실측에서 가장 큰 첨부가 35MB 였다 (설계서 6.4).
_CHUNK = 64 * 1024
FILES_DIR = "files"


class JiraSession:
    """이슈 하나를 raw/issue.json 과 files/* 와 issue.md 로 낸다.

    `issue.md` 를 마지막에 쓴다. 첨부의 최종 이름이 정해져야 링크를 적을 수 있다
    (설계서 6.4).
    """

    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self._client = client
        self._base_url = base_url

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> None:
        issue = await self._issue(source_path)

        async with open_sink("raw/issue.json") as sink:
            sink.write(json.dumps(issue, ensure_ascii=False, indent=2).encode() + b"\n")

        fields = issue.get("fields") or {}
        rendered = issue.get("renderedFields") or {}
        pairs = comment_pairs(issue)
        attachments = fields.get("attachment") or []
        slots = classify_attachments(
            [item.get("id") for item in attachments],
            rendered.get("description"),
            [(index, html) for index, _, html in pairs],
        )

        local_paths, skipped_links = await self._place_attachments(
            attachments, slots, open_sink
        )

        body_md = to_markdown(rendered.get("description"), local_paths)
        env_md = to_markdown(rendered.get("environment"), local_paths)
        files = file_records(attachments, slots, local_paths, skipped_links)
        text = self._issue_md(issue, body_md, env_md, files, local_paths)

        async with open_sink("issue.md", role="primary") as sink:
            sink.write(text.encode())

    async def _issue(self, issue_key: str) -> dict:
        """이슈 하나를 통째로 받는다. 무손실 보존을 위해 응답을 그대로 쓴다."""
        response = await self._client.get(
            f"/rest/api/2/issue/{issue_key}",
            params={"fields": "*all", "expand": "renderedFields"},
        )
        response.raise_for_status()
        return response.json()

    async def _place_attachments(
        self, attachments: list[dict], slots: dict, open_sink: SinkFactory
    ) -> tuple[dict[str, str], dict[str, str]]:
        """첨부를 files/ 밑에 평평하게 놓는다. 하나라도 실패하면 이슈 전체가 실패다.

        `taken` 은 이슈마다 빈 집합에서 시작한다. 대소문자만 다른 이름이 조용히
        덮어쓰이는 것을 막는다.
        """
        taken: set[str] = set()
        local_paths: dict[str, str] = {}
        skipped_links: dict[str, str] = {}

        for attachment in attachments:
            attachment_id = str(attachment.get("id"))
            slot = slots.get(attachment_id)
            if slot is None:
                continue
            if slot.category == CATEGORY_ATTACHMENT and should_skip(attachment):
                skipped_links[attachment_id] = attachment.get("content") or ""
                continue

            name = place_filename(attachment.get("filename") or "", attachment_id, taken)
            await self._stream(attachment.get("content") or "", f"{FILES_DIR}/{name}", open_sink)
            local_paths[attachment_id] = f"{FILES_DIR}/{name}"

        return local_paths, skipped_links

    async def _stream(self, url: str, name: str, open_sink: SinkFactory) -> None:
        """받는 대로 흘려보낸다. 메모리에 모으지 않는다."""
        async with self._client.stream("GET", url) as response:
            response.raise_for_status()
            async with open_sink(name) as sink:
                async for chunk in response.aiter_bytes(_CHUNK):
                    sink.write(chunk)

    def _issue_md(
        self,
        issue: dict,
        body_md: str,
        env_md: str,
        files: list[dict],
        local_paths: dict[str, str],
    ) -> str:
        """제목과 Issue Info 표와 본문, 그 뒤에 내용이 있는 절만 잇는다.

        frontmatter 를 두지 않는다. `---` 블록은 파일 맨 앞에 있을 때만 frontmatter 로
        읽히는데, H1 제목이 그 앞을 차지하면 사람에게도 기계에게도 안 읽힌다.
        """
        fields = issue.get("fields") or {}
        text = "# {} {}\n\n".format(issue.get("key", ""), fields.get("summary") or "")
        text += "## Issue Info\n\n" + render_details_table(issue, self._base_url)
        text += "\n## Description\n\n" + body_md + "\n"

        stored = sum(1 for record in files if record.get("path") or record.get("url"))
        sections = (
            ("Environment", env_md),
            (f"Attachments ({stored})", render_attachments(files)),
            ("Comments", render_comments(issue, local_paths)),
            ("Work Log", render_worklog(issue)),
        )
        for heading, body in sections:
            if not body:
                continue
            # 줄바꿈으로 끝나지 않으면 뒤의 --- 와 붙어 수평선이 아니라 setext
            # 제목 밑줄로 읽힌다. 한 줄을 보장해서 막는다.
            tail = body if body.endswith("\n") else body + "\n"
            text += f"\n---\n\n## {heading}\n\n" + tail
        return text
```

- [ ] **Step 4: `driver.py` 의 `open_session` 을 바꾼다**

`src/drivers/jira/driver.py` 의 `open_session` 을 아래로 바꾼다. 거절하던 두 줄을 지운다.

```python
    @contextlib.asynccontextmanager
    async def open_session(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[Session]:
        """접속 하나를 열어 둔다. 이슈 여러 건을 같은 클라이언트로 받는다."""
        assert isinstance(config, JiraConnectConfig)
        try:
            async with self._client(config, timeout_seconds, secret) as client:
                yield JiraSession(client, base_url_of(config))
        except httpx.HTTPError as exc:
            raise CollectFailure(collect_error_of(exc), str(exc)) from exc
```

`_client(config, timeout_seconds, secret)` 는 `httpx.AsyncClient` 를 돌려주고 그것이 async 컨텍스트 매니저다. 인자 순서를 지킨다.

`output_name` 은 이제 `_drain` 이 부르지 않지만 프로토콜에 남아 있다. `NotImplementedError` 를 내는 대신 대표 산출물 이름을 답하게 한다.

```python
    def output_name(self, source_path: str) -> str:
        """대표 산출물이다. 실제 이름은 `JiraSession.copy_all` 이 정한다."""
        return "issue.md"
```

- [ ] **Step 5: 오류 분류를 붙인다**

`driver.py` 에 HTTP 상태를 우리 분류로 옮기는 함수를 더한다. 자리는 `probe_code_of` 옆이다.

```python
def collect_error_of(exc: Exception) -> CollectErrorCode:
    """수집 중의 예외를 우리 분류로 옮긴다. 표는 설계서 7절이다."""
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status in (401, 403):
            return CollectErrorCode.AUTH_FAILED
        if status == 404:
            return CollectErrorCode.SOURCE_NOT_FOUND
        if status == 429 or status >= 500:
            return CollectErrorCode.SOURCE_BUSY
        return CollectErrorCode.UNKNOWN
    if isinstance(exc, httpx.TimeoutException):
        return CollectErrorCode.TIMEOUT
    if isinstance(exc, httpx.TransportError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.UNKNOWN
```

`session.py` 가 내는 `httpx.HTTPStatusError` 가 `open_session` 의 `except` 까지 올라오므로 분류는 한 자리에서 끝난다. `response.json()` 이 실패하는 경우(`json.JSONDecodeError`)는 `UNKNOWN` 으로 떨어진다.

- [ ] **Step 6: 잘림 감지를 이식한다**

`jira-collector` 의 `_truncations` 를 `session.py` 로 가져온다. 댓글 페이지네이션을 넣지 않는 대신 잘렸다는 사실만 붙잡는다 (설계서 9절).

```python
def _truncations(issue: dict) -> list[str]:
    """서버가 알려 준 총건수보다 적게 왔으면 잘린 것이다.

    페이징하지 않는다. 잘렸다는 사실만 붙잡아 issue.md 에 남긴다. 총건수 원본은
    raw/issue.json 에 그대로 있다.
    """
    comment = (issue.get("fields") or {}).get("comment") or {}
    total = comment.get("total")
    returned = len(comment.get("comments") or [])
    if isinstance(total, int) and total > returned:
        return [f"댓글이 잘렸습니다. 서버가 {total}건이라는데 응답에 {returned}건만 왔습니다"]
    return []
```

**표시하는 자리를 `issue.md` 로 정한다.** 원본은 `partial` 이라는 이슈 상태로 표시하는데, 우리 `RunReport.state` 에는 `SUCCEEDED` 와 `FAILED` 뿐이라 그 값을 놓을 칸이 없다. 상태를 늘리면 오케스트레이터의 콜백 해석도 같이 봐야 하고 그것은 이 범위 밖이다. 읽는 사람이 실제로 보는 자리가 `issue.md` 이므로 거기 남긴다.

`_issue_md` 의 `sections` 앞에 한 줄을 더한다.

```python
        for warning in _truncations(issue):
            text += f"\n> 주의: {warning}\n"
```

검사를 `tests/unit/test_jira_collect.py` 에 더한다.

```python
def test_a_truncated_comment_list_is_recorded() -> None:
    """페이징하지 않는 대신 잘렸다는 사실을 issue.md 에 남긴다 (설계서 9절)."""
    from src.drivers.jira.session import _truncations

    issue = {"fields": {"comment": {"total": 300, "comments": [{}, {}]}}}
    assert _truncations(issue) == [
        "댓글이 잘렸습니다. 서버가 300건이라는데 응답에 2건만 왔습니다"
    ]
    assert _truncations({"fields": {"comment": {"total": 2, "comments": [{}, {}]}}}) == []
```

- [ ] **Step 7: 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest -q
uv run --no-sync --extra dev ruff check src tests
uv run --no-sync --extra dev mypy src
```

Expected: PASS 이고 ruff 와 mypy 가 깨끗하다. Task 0 Step 3 에서 적어 둔 기존 실패만 남는다.

- [ ] **Step 8: 문체 검사를 돈다**

```bash
cd /d/workspace_py/AIRDP/backend/ardp-connector
uv run --no-sync --extra dev pytest tests/architecture -q
```

Expected: PASS. 이식한 파일에 `«»` 나 `「」` 가 남아 있으면 여기서 잡힌다.

- [ ] **Step 9: 커밋한다**

`commit-style` 스킬을 호출한 다음 커밋한다.

```bash
cd /d/workspace_py/AIRDP
git add backend/ardp-connector/src/drivers/jira \
        backend/ardp-connector/tests/unit/test_jira_collect.py
git commit
```

- [ ] **Step 10: 전체 검사를 돈다**

```bash
cd /d/workspace_py/AIRDP
make check
```

Expected: Task 0 Step 3 에서 적어 둔 기존 실패 외에 새로 깨진 것이 없다.

> 루트 아키텍처 검사 4건은 `main` 에서 이미 실패하고 있을 수 있다. 이 작업이 만든 실패인지는 `git stash` 후 다시 돌려 비교한다.

---

## 배포 메모

이 계획은 코드까지다. 개발서버 반영은 별개이고 **이번은 재시작이 아니라 재빌드다.** `markdownify` 가 늘었다 (설계서 6.2).

```bash
docker compose build connector
docker compose up -d connector-migrate
docker compose up -d --force-recreate connector
```

`--remove-orphans` 를 쓰지 않는다.

DDL 008 은 `connector-migrate` 가 적용한다. 컬럼 추가 하나뿐이라 기존 행에 영향이 없고, `outputs` 가 NULL 인 run 은 보고할 때 기존 세 컬럼으로 한 줄짜리 목록을 만든다 (Task 2 의 `_one_output`).

## 이 계획이 하지 않는 것

- **오케스트레이터를 고치지 않는다.** 최상위 `size_bytes` 를 남겨 호환을 유지한다. `outputs[].bytes` 의 합을 읽도록 고치는 것은 별건이다.
- **표시 이름을 다루지 않는다.** `orc_run.input_name` 은 [2026-09-21-orchestrator-run-input-name.md](2026-09-21-orchestrator-run-input-name.md) 다.
- **댓글 페이지네이션을 넣지 않는다.** 잘림 감지만 이식한다.
- **프론트엔드를 건드리지 않는다.**
- **`walk` 를 고치지 않는다.** 스캔 항목은 이슈 단위 그대로다.
- **`Driver.output_name` 을 프로토콜에서 빼지 않는다.** Task 1 이후로 `_drain` 이 부르지 않게 되지만, 지우는 판단은 이 범위 밖이다.

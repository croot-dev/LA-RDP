"""전송 한 건과, 그것을 실제로 실행하는 워커와 디스패처.

전송 한 건(`transfer_one`)은 세션을 여기서 만들지 않고 인자로 받는다. 세션이
죽었을 때 새로 여는 것은 워커의 일이다. 이 함수는 `Session.copy_all` 이
낸 `CollectFailure` 를 그대로 올려 보내고 되살리지 않는다.

워커와 디스패처(`CollectRunner`)가 그 위에 있다. 디스패처는 큐를 보고
커넥션마다 워커 수를 맞추고, 워커는 접속 하나를 유지한 채 자기 커넥션의 run 을
계속 옮긴다.
"""

from __future__ import annotations

import asyncio
import contextlib
import errno
import hashlib
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from functools import partial
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import gettempdir
from typing import IO, NamedTuple
from uuid import uuid4

import asyncpg
import httpx
from botocore.exceptions import ConnectionError as BotoConnectionError
from botocore.exceptions import ReadTimeoutError
from pydantic import BaseModel, ValidationError

from src.config import Settings
from src.domain import CollectRun, RunReport
from src.drivers.base import Driver, Session, Sink
from src.drivers.registry import get_driver
from src.enums import RETRYABLE_ERROR_CODES, CollectErrorCode, ItemStatus
from src.errors import CollectFailure, ConnectorError, JobConnectionUnavailable
from src.repositories.collect_runs import CollectRunRepository
from src.storage import ObjectStore

#: 함수 안에서 만들지 않는다. 호출할 때마다 조회가 발생한다.
_log = logging.getLogger("connector.collect")

#: 콜백 `status` 의 어휘다. 계약(루트 contracts/interface.md 2.2절)이 정한 둘이다.
CALLBACK_COMPLETED = "COMPLETED"
CALLBACK_FAILED = "FAILED"


class _Hashing:
    """파일에 쓰면서 같은 바이트로 해시와 크기를 센다.

    드라이버가 요구하는 것은 `write` 하나뿐이라 여기 끼워 넣을 수 있다.
    """

    def __init__(self, fh: IO[bytes], on_progress: Callable[[], None] | None = None) -> None:
        self._fh = fh
        self._digest = hashlib.sha256()
        self._on_progress = on_progress
        self.size = 0

    def write(self, data: bytes) -> int:
        self._fh.write(data)
        self._digest.update(data)
        self.size += len(data)
        # 살아 있다고 판단하는 근거는 바이트가 실제로 움직였는가다. 드라이버가 이
        # write 를 다른 스레드에서 부르므로 콜백이 하는 일은 dict 대입 하나여야 한다.
        if self._on_progress is not None:
            self._on_progress()
        return len(data)

    def hexdigest(self) -> str:
        return self._digest.hexdigest()


def _of_upload_exception(exc: Exception) -> CollectErrorCode:
    """스토리지 예외를 우리 분류로 옮긴다. 유형별 판별은 여기서 끝난다.

    연결 자체가 안 되는 것만 재시도 대상이다. 연결은 됐는데 거절당한 것과 우리가
    잘못 보낸 것은 다시 보내도 같은 결과라 재시도 대상이 아니다.
    """
    if isinstance(exc, BotoConnectionError | ReadTimeoutError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.STORAGE_FAILED


def _of_temp_file_exception(exc: OSError) -> CollectErrorCode:
    """임시 파일 I/O 예외를 우리 분류로 옮긴다. 여기는 우리 쪽 로컬 디스크다.

    errno 가 없는 OSError 는 UNKNOWN 으로 둔다. 모르는 것을 재시도 대상으로
    올리면 재시도 예산만 태운다.
    """
    if exc.errno in (errno.ENOSPC, errno.EDQUOT):
        return CollectErrorCode.DISK_FULL
    return CollectErrorCode.UNKNOWN


def _new_http_client() -> httpx.AsyncClient:
    """콜백을 보낼 클라이언트. 테스트가 이 이름을 `httpx.MockTransport` 로 바꿔 끼운다."""
    return httpx.AsyncClient(timeout=10.0)


def component_version() -> str:
    """이 코드가 만든 결과라는 표시. 배포명이 실제와 다르면 조용히 "unknown" 이 된다."""
    try:
        return version("ardp-connector")
    except PackageNotFoundError:
        return "unknown"


def callback_payload(report: RunReport, component_version: str) -> dict[str, object]:
    """콜백 본문이다. 모양은 계약 2.2절이 정한다.

    성공이면 `status_msg` 가 LINEAGE_INFO JSON 이다. 최상위 `size_bytes` 는
    규격에 없지만 남긴다. 오케스트레이터의 `size_of()` 가 그 키를 읽고, 빼면
    기존 run 까지 화면의 크기 칸이 빈다 (설계서 5.3).
    """
    if report.state is ItemStatus.SUCCEEDED:
        outputs = report.outputs or _one_output(report)
        primary = next((o for o in outputs if o.get("role") == "primary"), outputs[0])
        info: dict[str, object] = {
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
        }
        if report.extra:
            info.update(report.extra)
        return {
            "status": CALLBACK_COMPLETED,
            "status_msg": json.dumps(info, ensure_ascii=False),
            "output_uri": primary["uri"],
            "component_version": component_version,
        }
    return {
        "status": CALLBACK_FAILED,
        "status_msg": json.dumps({"error_code": report.error_code, "error": report.error}),
        "output_uri": None,
        "component_version": component_version,
    }


def _source_of(driver: Driver, config: BaseModel, source_path: str) -> dict[str, object]:
    """LINEAGE_INFO 의 `source` 공통 칸이다.

    `connection_info` 는 커넥션 목록의 접속 정보 열과 같은 값이라 자격증명이 없다.
    """
    return {
        "type": driver.connection_type,
        "connection_info": driver.summarize(config).primary,
        "path": driver.lineage_path(config, source_path),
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


def _moment(value: datetime | None) -> str | None:
    """JSON 에 실을 수 있는 모양으로 바꾼다. 모르는 것은 `null` 로 둔다."""
    return value.isoformat() if value is not None else None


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
) -> tuple[list[Output], str, dict[str, object]]:
    """run 하나를 원천에서 스토리지로 옮긴다. 놓은 파일 목록과 원본 해시, 부가 정보를 돌려준다.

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
            made.append(Output(uri, name, sink.size, f"sha256:{sink.hexdigest()}", role))
        finally:
            tmp.unlink(missing_ok=True)

    extra = await session.copy_all(run.source_path, open_sink)
    primary = next((o for o in made if o.role == "primary"), None)
    if primary is None:
        raise CollectFailure(CollectErrorCode.UNKNOWN, "드라이버가 primary 산출물을 내지 않았다")
    return made, primary.sha256, extra


class CollectRunner:
    """디스패처 하나와, 커넥션마다 붙는 전송 워커들.

    상한을 항목을 선점하는 조건으로 건다. 선점한 뒤에 세마포어에서 기다리게 하면
    같은 커넥션의 워커들이 슬롯을 점유한 채 아무 일도 안 한다 (설계문서 0002 6장).
    """

    def __init__(self, pool: asyncpg.Pool, settings: Settings) -> None:
        self._settings = settings
        self._repository = CollectRunRepository(pool)
        self._store = ObjectStore(settings)
        # 비우면 시스템 임시 디렉터리다. 빈 문자열을 그대로 Path 에 넣으면 현재
        # 디렉터리가 되어 작업 디렉터리에 파일을 흘리게 된다.
        self._temp_dir = (
            Path(settings.collect_temp_dir) if settings.collect_temp_dir else Path(gettempdir())
        )
        self._workers: dict[int, set[asyncio.Task[None]]] = {}
        #: run_id -> 마지막으로 바이트가 움직인 시각(monotonic). 끝난 run 은 지운다.
        self._progress: dict[str, float] = {}
        self._last_refresh = time.monotonic()
        #: 새 요청이 들어왔다는 신호. 폴링 주기를 기다리지 않고 바로 한 주기 실행한다.
        self._wake = asyncio.Event()
        #: 서비스가 종료된다는 신호다. 워커는 다음 run 을 선점하기 전에 이것을 확인한다.
        self._stopping = asyncio.Event()
        self._loop_task: asyncio.Task[None] | None = None
        self._report_task: asyncio.Task[None] | None = None

    # ── 바깥이 부르는 것 ────────────────────────────────────────────
    async def start(self) -> None:
        """디스패처 루프와 보고 루프를 띄운다. 두 번 불러도 하나씩만 실행된다.

        보고는 전송과 다른 주기로 따로 실행된다. 같은 루프에 얹으면 전송이 밀릴 때
        보고까지 함께 밀린다. 띄우기 전에 남은 임시 파일부터 지운다.
        """
        self._purge_stale_temp_files()
        if self._loop_task is None:
            self._loop_task = asyncio.create_task(self._loop())
        if self._report_task is None:
            self._report_task = asyncio.create_task(self._report_loop())

    def _purge_stale_temp_files(self) -> None:
        """죽은 프로세스가 남긴 `collect-*.tmp` 를 지운다 (설계문서 0002 7장).

        기준을 `collect_requeue_after_minutes` 로 두면 진행 중인 전송의 파일은
        건드리지 않는다. 지우다 실패해도 기동을 막지 않는다.
        """
        cutoff = time.time() - self._settings.collect_requeue_after_minutes * 60
        removed = 0
        try:
            candidates = list(self._temp_dir.glob("collect-*.tmp"))
        except OSError:
            _log.warning("임시 디렉터리를 읽지 못했다: %s", self._temp_dir, exc_info=True)
            return
        for path in candidates:
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
                    removed += 1
            except OSError:  # noqa: PERF203 (한 건의 실패가 나머지 정리를 막으면 안 된다)
                _log.warning("남은 임시 파일을 지우지 못했다: %s", path, exc_info=True)
        if removed:
            _log.info("기동 전에 남은 임시 파일 %d개를 지웠다: %s", removed, self._temp_dir)

    def wake(self) -> None:
        """새 요청을 접수했다는 신호다. 폴링 주기를 기다리지 않고 바로 한 주기 실행한다."""
        self._wake.set()

    async def stop(self) -> None:
        """새 run 을 선점하지 않고, 진행 중인 전송이 끝나기를 기다린다.

        상한을 넘겨도 강제로 끊지 않는다. 끊으면 스토리지에 잘린 파일이 남는다.
        남은 행은 갱신이 멈추므로 다음 기동에서 `requeue_stale` 이 회수한다.
        """
        self._stopping.set()
        self._wake.set()
        if self._loop_task is not None:
            await self._loop_task
            self._loop_task = None
        if self._report_task is not None:
            await self._report_task
            self._report_task = None

        pending = [task for tasks in self._workers.values() for task in tasks if not task.done()]
        if not pending:
            return
        _, still_running = await asyncio.wait(
            pending, timeout=self._settings.collect_shutdown_grace_seconds
        )
        if still_running:
            _log.warning(
                "종료 유예 시간 안에 끝내지 못한 전송이 %d개 있다. 다음 기동 때 회수된다",
                len(still_running),
            )

    async def wait_idle(self) -> None:
        """워커가 다 끝나기를 기다린다. 테스트가 쓰는 자리이고 운영 코드는 부르지 않는다."""
        while True:
            pending = [t for tasks in self._workers.values() for t in tasks if not t.done()]
            if not pending:
                return
            await asyncio.gather(*pending, return_exceptions=True)

    async def tick_once(self) -> None:
        """한 주기. 죽은 워커의 run 을 회수하고, 살아 있는 것을 갱신하고, 워커를 보충한다."""
        requeued = await self._repository.requeue_stale(
            older_than_minutes=self._settings.collect_requeue_after_minutes
        )
        if requeued:
            _log.warning("갱신이 멈춘 run %d개를 대기로 되돌렸다", requeued)
        await self._refresh_progressing_claims()
        await self._top_up_workers()

    async def report_once(self) -> int:
        """아직 알리지 않은 종료 run 을 하나씩 보낸다. 보낸 수를 돌려준다.

        run 마다 주소가 달라 묶지 않는다. 2xx 를 받은 것만 reported_at 을 채우고,
        실패한 것은 다음 주기에 다시 보낸다. 받는 쪽이 끝난 run 에도 200 을 주므로
        두 번 보내도 안전하다 (설계문서 0002 9장).

        한 건의 실패가 나머지를 막지 않게 건마다 감싼다. 잘못된 `callback_url` 은
        `httpx.HTTPError` 가 아니라 `InvalidURL` 이나 `ValueError` 를 낸다.
        """
        reports = await self._repository.unreported(limit=self._settings.collect_report_batch_size)
        if not reports:
            return 0

        current_version = component_version()
        sent = 0
        async with _new_http_client() as client:
            for report in reports:
                if self._stopping.is_set():
                    break
                try:
                    payload = callback_payload(report, current_version)
                    response = await client.post(report.callback_url, json=payload)
                    if not response.is_success:
                        _log.warning(
                            "콜백이 실패 응답을 반환했다. 다음 주기에 다시 보낸다: "
                            "run_id=%s status=%d",
                            report.run_id,
                            response.status_code,
                        )
                        continue
                    await self._repository.mark_reported(report.run_id)
                    sent += 1
                except Exception:  # noqa: BLE001 (한 건의 실패로 나머지가 막히면 안 된다)
                    _log.exception(
                        "run %s 의 보고가 실패했다. 다음 주기에 다시 시도한다", report.run_id
                    )
        return sent

    async def _report_loop(self) -> None:
        """`collect_report_interval_seconds` 마다 `report_once` 를 한 번 실행한다."""
        while not self._stopping.is_set():
            try:
                await self.report_once()
            except Exception:  # noqa: BLE001 (한 주기의 실패로 보고 루프가 죽지 않는다)
                _log.exception("보고 주기가 예외로 끝났다. 다음 주기에 다시 실행한다")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    self._stopping.wait(), timeout=self._settings.collect_report_interval_seconds
                )

    # ── 디스패처 ────────────────────────────────────────────────────
    async def _loop(self) -> None:
        """`collect_queue_poll_seconds` 마다, 또는 `wake()` 가 오면 바로 한 주기."""
        while not self._stopping.is_set():
            # 주기를 시작하기 전에 지운다. 실행 중에 온 신호를 잃지 않기 위해서다.
            self._wake.clear()
            try:
                await self.tick_once()
            except Exception:  # noqa: BLE001 (한 주기의 실패로 디스패처가 죽지 않는다)
                _log.exception("디스패처 주기가 예외로 끝났다. 다음 주기에 다시 실행한다")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    self._wake.wait(), timeout=self._settings.collect_queue_poll_seconds
                )

    async def _refresh_progressing_claims(self) -> None:
        """진행이 있었던 run 만 `claimed_at` 을 민다.

        무조건 갱신하면 워커가 멈춰 있어도 살아 있는 것으로 보인다 (설계문서 0002 6장).
        """
        now = time.monotonic()
        if now - self._last_refresh < self._settings.collect_claim_refresh_seconds:
            return
        self._last_refresh = now
        window = self._settings.collect_claim_refresh_seconds
        progressing = [run_id for run_id, at in self._progress.items() if now - at <= window]
        await self._repository.refresh_claims(progressing)

    async def _top_up_workers(self) -> None:
        """커넥션마다 부족한 만큼 워커를 띄운다. 두 가지 상한을 띄우기 전에 확인한다."""
        if self._stopping.is_set():
            return
        waiting = await self._repository.waiting_by_connection()
        if not waiting:
            return

        budget = self._settings.collect_max_concurrent_transfers - self._busy()
        for job_connection_id, count in sorted(waiting.items()):
            if budget <= 0:
                return
            running = len(self._live(job_connection_id))
            # 대기 run 보다 많이 띄우지 않는다. 접속만 열고 아무 일도 못 하고 끝나는
            # 워커는 고객 원천에 로그인 한 번을 그냥 쓰는 것이다.
            room = min(self._settings.collect_max_transfers_per_connection, count) - running
            for _ in range(min(room, budget)):
                self._spawn(job_connection_id)
                budget -= 1

    def _live(self, job_connection_id: int) -> set[asyncio.Task[None]]:
        """아직 실행 중인 워커. 끝난 태스크는 콜백이 지우지만 그 사이가 있다."""
        return {t for t in self._workers.get(job_connection_id, set()) if not t.done()}

    def _busy(self) -> int:
        return sum(len(self._live(ref)) for ref in self._workers)

    def _spawn(self, job_connection_id: int) -> None:
        task = asyncio.create_task(self._worker(job_connection_id))
        self._workers.setdefault(job_connection_id, set()).add(task)
        task.add_done_callback(partial(self._on_worker_done, job_connection_id))

    def _on_worker_done(self, job_connection_id: int, task: asyncio.Task[None]) -> None:
        """`_worker` 를 벗어난 예외는 여기에서만 잡힌다. 잡지 않으면 asyncio 가 묻어 버린다."""
        self._workers.get(job_connection_id, set()).discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            _log.error("전송 워커가 처리되지 않은 예외로 끝났다", exc_info=exc)

    # ── 워커 ────────────────────────────────────────────────────────
    async def _worker(self, job_connection_id: int) -> None:
        """커넥션 하나에 붙어서 자기 몫을 다 옮기고 끝난다.

        접속을 유지한 채 반복한다. 파일마다 접속을 새로 열면 10만 개를 옮길 때
        로그인이 10만 번이다. 일이 없으면 종료한다. 놀려 두면 서버가 끊는다.
        """
        worker_id = f"{job_connection_id}:{uuid4().hex[:8]}"

        try:
            found = await self._repository.fetch_connection(job_connection_id)
        except JobConnectionUnavailable as exc:
            # 우리 DB 문제라 run 자체는 잘못이 없다. 재시도 예산을 쓰지 않고 미룬다.
            await self._settle_all_waiting(
                job_connection_id, worker_id, CollectErrorCode.UNREACHABLE, str(exc)
            )
            return
        if found is None:
            # 조용히 넘어가면 그 run 들이 계속 대기 상태로 남는다. 오케스트레이터는
            # 기다리고, 아무도 그 사실을 모른다.
            await self._settle_all_waiting(
                job_connection_id,
                worker_id,
                CollectErrorCode.CONNECTION_NOT_FOUND,
                f"접속 정보 사본을 찾지 못했다: job_connection_id={job_connection_id}",
            )
            return

        connection_type, config, secret = found
        try:
            driver = get_driver(connection_type)
            parsed = driver.config_model.model_validate(config)
        except (ConnectorError, ValidationError) as exc:
            # 사본은 있는데 그 값으로 원천에 접속할 수가 없다. 다시 해도 같다.
            await self._settle_all_waiting(
                job_connection_id, worker_id, CollectErrorCode.UNKNOWN, str(exc)
            )
            return

        try:
            async with driver.open_session(
                parsed, secret, timeout_seconds=self._settings.source_timeout_seconds
            ) as session:
                await self._drain(session, driver, parsed, job_connection_id, worker_id)
        except CollectFailure as failure:
            # 접속을 못 열었다. `_drain` 은 run 마다 다 잡으므로 여기로 올라오는 것은
            # `open_session` 뿐이다. 이 커넥션의 대기 run 전부가 같은 이유로 못 간다.
            await self._settle_all_waiting(
                job_connection_id, worker_id, failure.code, failure.message
            )

    async def _drain(
        self,
        session: Session,
        driver: Driver,
        config: BaseModel,
        job_connection_id: int,
        worker_id: str,
    ) -> None:
        """접속 하나로 계속 선점해서 옮긴다. 선점할 것이 없으면 끝낸다."""
        while not self._stopping.is_set():
            run = await self._repository.claim_one(
                job_connection_id=job_connection_id, worker_id=worker_id
            )
            if run is None:
                return
            # 산출물 이름은 드라이버가 정한다. 유형별 분기는 드라이버 안에서 끝난다.
            output_prefix = run.output_prefix
            # 첫 청크가 오기 전에도 살아 있는 것으로 봐야 한다. 큰 파일은 첫 바이트까지
            # 시간이 걸리고, 그 사이에 회수되면 두 번 옮긴다.
            self._progress[run.run_id] = time.monotonic()
            try:
                outputs, source_hash, extra = await transfer_one(
                    session,
                    self._store,
                    run,
                    output_prefix=output_prefix,
                    temp_dir=self._temp_dir,
                    on_progress=partial(self._note_progress, run.run_id),
                )
            except CollectFailure as failure:
                if await self._settle(run, failure.code, failure.message):
                    # 재시도 대상 코드는 원천 접속에 문제가 있었다는 뜻이고, 그러면 이
                    # 세션이 아직 쓸 수 있는지 알 수 없다. 묻지 않고 버린다.
                    return
            except Exception as exc:  # noqa: BLE001 (분류하지 않은 예외 하나로 워커가 죽지 않는다)
                _log.exception("분류하지 못한 실패다: run_id=%s", run.run_id)
                await self._settle(run, CollectErrorCode.UNKNOWN, f"{type(exc).__name__}: {exc}")
            else:
                primary = next(o for o in outputs if o.role == "primary")
                await self._repository.mark_succeeded(
                    run.run_id,
                    output_uri=primary.uri,
                    size_bytes=sum(o.bytes for o in outputs),
                    source_hash=source_hash,
                    outputs=[o._asdict() for o in outputs],
                    extra={**(extra or {}), "source": _source_of(driver, config, run.source_path)},
                )
            finally:
                self._progress.pop(run.run_id, None)

    def _note_progress(self, run_id: str) -> None:
        """`_Hashing.write` 가 드라이버 스레드에서 호출한다. dict 대입 하나로 끝낸다."""
        self._progress[run_id] = time.monotonic()

    async def _settle(self, run: CollectRun, code: CollectErrorCode, message: str) -> bool:
        """실패 하나를 정리하고, 이 세션을 버려야 하는가를 돌려준다.

        재시도 대상이면 실패가 아니라 나중에 다시 시도하는 것이다. 대기 시간은
        `collect_retry_delay_seconds` 에서 시작해 재시도마다 3배가 된다.
        """
        retryable = code in RETRYABLE_ERROR_CODES
        if retryable and run.retry_count < self._settings.collect_max_retries:
            delay = self._settings.collect_retry_delay_seconds * 3**run.retry_count
            await self._repository.defer(run.run_id, delay_seconds=delay)
        else:
            await self._repository.mark_failed(run.run_id, code=code, message=message)
        return retryable

    async def _settle_all_waiting(
        self,
        job_connection_id: int,
        worker_id: str,
        code: CollectErrorCode,
        message: str,
    ) -> None:
        """커넥션 자체가 되지 않는 경우다. 지금 선점할 수 있는 run 전부에 같은 결과를 준다.

        재시도 예산은 쓰지 않는다. 시도된 적이 없는 run 이라, 예산을 깎으면 원천이
        20초 안 뜨는 것만으로 전부 failed 가 된다 (설계문서 0002 6장).
        """
        retryable = code in RETRYABLE_ERROR_CODES
        settled = 0
        while not self._stopping.is_set():
            run = await self._repository.claim_one(
                job_connection_id=job_connection_id, worker_id=worker_id
            )
            if run is None:
                break
            if retryable:
                await self._repository.defer(
                    run.run_id,
                    delay_seconds=self._settings.collect_retry_delay_seconds,
                    count_retry=False,
                )
            else:
                await self._repository.mark_failed(run.run_id, code=code, message=message)
            settled += 1
        if settled:
            _log.warning(
                "커넥션 %d 의 대기 run %d개를 %s 로 정리했다: %s",
                job_connection_id,
                settled,
                code,
                message,
            )

"""수집 대기 run 을 처리하는 디스패처, 전송 워커, 보고 루프를 실행한다.

디스패처는 커넥션마다 워커를 띄우고, 워커는 원천 세션 하나로 run 을 선점해 결과를 기록한다.
선점·회수·재시도 규칙의 근거는 `docs/design/0002-collection.md` 의 `큐와 워커` 절에 있다.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from functools import partial
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4

import asyncpg
from pydantic import BaseModel, ValidationError

from src.config import Settings
from src.domain import CollectRun
from src.drivers.base import Driver, Session
from src.drivers.registry import get_driver
from src.enums import RETRYABLE_ERROR_CODES, CollectErrorCode
from src.errors import CollectFailure, ConnectorError, JobConnectionUnavailable
from src.repositories.collect_runs import CollectRunRepository
from src.services.collect.reporting import send_reports
from src.services.collect.transfer import transfer_one
from src.storage import ObjectStore

#: 워커와 보고가 같은 로거 이름을 쓴다. 운영 로그를 검색하는 조건을 유지하기 위해서다.
_log = logging.getLogger("connector.collect")


def component_version() -> str:
    """설치된 `ardp-connector` 패키지 버전을 반환한다.

    접수 응답과 콜백의 `component_version` 에 쓴다.


    패키지 메타데이터를 찾지 못하면 예외를 내지 않고 `"unknown"` 을 반환한다.
    """
    try:
        return version("ardp-connector")
    except PackageNotFoundError:
        return "unknown"


def _source_of(driver: Driver, config: BaseModel, source_path: str) -> dict[str, object]:
    """LINEAGE_INFO 의 `source` 항목(원천 유형, 접속 정보, 원천 경로)을 만든다.

    `connection_info` 는 커넥션 목록 화면의 접속 정보 열과 같은 값이므로 자격증명을 포함하지 않는다.
    """
    return {
        "type": driver.connection_type,
        "connection_info": driver.summarize(config).primary,
        "path": driver.lineage_path(config, source_path),
    }


class CollectRunner:
    """수집 디스패처 1개와 커넥션별 전송 워커를 관리한다.

    동시 전송 상한은 워커를 띄우기 전에 확인한다. 워커가 run 을 선점한 뒤 세마포어에서 기다리면
    전송하지 않는 run 이 running 상태로 묶여 있게 되기 때문이다.
    """

    def __init__(self, pool: asyncpg.Pool, settings: Settings) -> None:
        self._settings = settings
        self._repository = CollectRunRepository(pool)
        self._store = ObjectStore(settings)
        # 설정이 비어 있으면 시스템 임시 디렉터리를 쓴다. 빈 문자열을 그대로 `Path` 에
        # 넣으면 현재 디렉터리가 되어 작업 디렉터리에 임시 파일이 남기 때문이다.
        self._temp_dir = (
            Path(settings.collect_temp_dir) if settings.collect_temp_dir else Path(gettempdir())
        )
        self._workers: dict[int, set[asyncio.Task[None]]] = {}
        #: run_id 별로 마지막으로 바이트를 기록한 시각(monotonic)이다. 끝난 run 은 제거한다.
        self._progress: dict[str, float] = {}
        self._last_refresh = time.monotonic()
        #: 새 요청 접수 신호다. 디스패처는 폴링 주기를 기다리지 않고 바로 다음 주기를 실행한다.
        self._wake = asyncio.Event()
        #: 서비스 종료 신호다. 워커는 다음 run 을 선점하기 전에 이 값을 확인한다.
        self._stopping = asyncio.Event()
        self._loop_task: asyncio.Task[None] | None = None
        self._report_task: asyncio.Task[None] | None = None

    # ── 앱과 테스트가 호출하는 메서드 ──────────────────────────────
    async def start(self) -> None:
        """디스패처 루프와 보고 루프를 시작한다. 여러 번 호출해도 루프는 하나씩만 실행된다.

        시작하기 전에 이전 프로세스가 남긴 임시 파일을 지운다. 보고는 전송과 별도 주기로
        실행한다. 같은 루프에서 실행하면 전송이 지연될 때 보고도 함께 지연되기 때문이다.
        """
        self._purge_stale_temp_files()
        if self._loop_task is None:
            self._loop_task = asyncio.create_task(self._loop())
        if self._report_task is None:
            self._report_task = asyncio.create_task(self._report_loop())

    def _purge_stale_temp_files(self) -> None:
        """이전 프로세스가 남긴 `collect-*.tmp` 파일을 지운다.

        수정 시각이 `collect_requeue_after_minutes` 보다 오래된 파일만 지우므로 진행 중인 전송의
        파일은 지우지 않는다. 삭제에 실패해도 기동은 계속한다.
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
            except OSError:  # noqa: PERF203 (파일 하나의 삭제 실패가 나머지 정리를 막지 않게 한다)
                _log.warning("남은 임시 파일을 지우지 못했다: %s", path, exc_info=True)
        if removed:
            _log.info("기동 전에 남은 임시 파일 %d개를 지웠다: %s", removed, self._temp_dir)

    def wake(self) -> None:
        """새 요청 접수를 알린다. 디스패처는 폴링 주기를 기다리지 않고 바로 한 주기를 실행한다."""
        self._wake.set()

    async def stop(self) -> None:
        """새 run 선점을 멈추고 진행 중인 전송을 `collect_shutdown_grace_seconds` 동안 기다린다.

        일부만 쓴 파일이 남지 않도록 유예 시간이 지나도 전송을 취소하지 않는다. 끝나지 않은 run 은
        다음 기동 후 `requeue_stale` 이 대기로 되돌린다.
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
        """모든 워커가 끝날 때까지 기다린다. 테스트 전용이며 운영 코드는 호출하지 않는다."""
        while True:
            pending = [t for tasks in self._workers.values() for t in tasks if not t.done()]
            if not pending:
                return
            await asyncio.gather(*pending, return_exceptions=True)

    async def tick_once(self) -> None:
        """디스패처 한 주기를 실행한다.

        갱신이 멈춘 run 을 대기 상태로 되돌리고, 진행 중인 run 의 선점 시각을 갱신한 뒤,
        부족한 워커를 띄운다.
        """
        requeued = await self._repository.requeue_stale(
            older_than_minutes=self._settings.collect_requeue_after_minutes
        )
        if requeued:
            _log.warning("갱신이 멈춘 run %d개를 대기로 되돌렸다", requeued)
        await self._refresh_progressing_claims()
        await self._top_up_workers()

    async def report_once(self) -> int:
        """보고하지 않은 종료 run 을 콜백으로 보내고, 보고 완료 기록까지 성공한 건수를 반환한다.

        이 메서드는 보고 대상만 읽는다. 본문 조립, 전송, `mark_reported` 기록은 `send_reports` 가
        한다.
        """
        reports = await self._repository.unreported(limit=self._settings.collect_report_batch_size)
        if not reports:
            return 0
        return await send_reports(
            reports,
            component_version(),
            repository=self._repository,
            stopping=self._stopping,
        )

    async def _report_loop(self) -> None:
        """`collect_report_interval_seconds` 마다 `report_once` 를 한 번 실행한다."""
        while not self._stopping.is_set():
            try:
                await self.report_once()
            except Exception:  # noqa: BLE001 (한 주기의 실패로 보고 루프가 끝나지 않게 한다)
                _log.exception("보고 주기가 예외로 끝났다. 다음 주기에 다시 실행한다")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    self._stopping.wait(), timeout=self._settings.collect_report_interval_seconds
                )

    # ── 디스패처 ────────────────────────────────────────────────────
    async def _loop(self) -> None:
        """`collect_queue_poll_seconds` 마다, 또는 `wake()` 가 호출되면 바로 한 주기를 실행한다."""
        while not self._stopping.is_set():
            # 주기를 시작하기 전에 신호를 지운다. 주기 실행 중에 들어온 신호를 잃지 않기 위해서다.
            self._wake.clear()
            try:
                await self.tick_once()
            except Exception:  # noqa: BLE001 (한 주기의 실패로 디스패처가 끝나지 않게 한다)
                _log.exception("디스패처 주기가 예외로 끝났다. 다음 주기에 다시 실행한다")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    self._wake.wait(), timeout=self._settings.collect_queue_poll_seconds
                )

    async def _refresh_progressing_claims(self) -> None:
        """최근 주기 안에 바이트를 기록한 run 의 `claimed_at` 을 주기마다 갱신한다.

        선점한 run 을 모두 갱신하면 멈춘 워커의 run 도 진행 중으로 보여 `requeue_stale` 이 회수하지
        못한다.
        """
        now = time.monotonic()
        if now - self._last_refresh < self._settings.collect_claim_refresh_seconds:
            return
        self._last_refresh = now
        window = self._settings.collect_claim_refresh_seconds
        progressing = [run_id for run_id, at in self._progress.items() if now - at <= window]
        await self._repository.refresh_claims(progressing)

    async def _top_up_workers(self) -> None:
        """커넥션마다 부족한 만큼 워커를 띄운다. 전체 상한과 커넥션별 상한을 먼저 확인한다."""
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
            # 대기 run 수보다 많이 띄우지 않는다. 선점할 run 이 없는 워커는 고객 원천에
            # 로그인만 하고 끝나기 때문이다.
            room = min(self._settings.collect_max_transfers_per_connection, count) - running
            for _ in range(min(room, budget)):
                self._spawn(job_connection_id)
                budget -= 1

    def _live(self, job_connection_id: int) -> set[asyncio.Task[None]]:
        """커넥션의 실행 중인 워커 태스크를 반환한다.

        끝난 태스크는 완료 콜백이 지우지만, 콜백이 실행되기 전까지는 목록에 남아 있어 여기서 거른다.
        """
        return {t for t in self._workers.get(job_connection_id, set()) if not t.done()}

    def _busy(self) -> int:
        return sum(len(self._live(ref)) for ref in self._workers)

    def _spawn(self, job_connection_id: int) -> None:
        task = asyncio.create_task(self._worker(job_connection_id))
        self._workers.setdefault(job_connection_id, set()).add(task)
        task.add_done_callback(partial(self._on_worker_done, job_connection_id))

    def _on_worker_done(self, job_connection_id: int, task: asyncio.Task[None]) -> None:
        """워커 태스크를 목록에서 지우고, `_worker` 가 처리하지 못한 예외를 로그로 남긴다.

        아무도 태스크 예외를 조회하지 않으면 태스크 객체가 회수될 때까지 예외가 로그에 나타나지
        않는다.
        """
        self._workers.get(job_connection_id, set()).discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            _log.error("전송 워커가 처리되지 않은 예외로 끝났다", exc_info=exc)

    # ── 워커 ────────────────────────────────────────────────────────
    async def _worker(self, job_connection_id: int) -> None:
        """커넥션 1개의 대기 run 을 전송하고, 선점할 run 이 없으면 종료한다.

        run 마다 로그인하지 않도록 원천 세션 하나를 여러 run 에 재사용한다. 대기 run 이 없을 때
        세션을 열어 두면 원천 서버가 유휴 접속을 끊으므로 종료한다.
        """
        worker_id = f"{job_connection_id}:{uuid4().hex[:8]}"

        try:
            found = await self._repository.fetch_connection(job_connection_id)
        except JobConnectionUnavailable as exc:
            # 접속 정보 사본을 조회하지 못한 것은 DB 문제라, UNREACHABLE 로 분류해 대기 run 을
            # 재시도 횟수 차감 없이 다시 예약한다.
            await self._settle_all_waiting(
                job_connection_id, worker_id, CollectErrorCode.UNREACHABLE, str(exc)
            )
            return
        if found is None:
            # 접속 정보 사본이 없으면 대기 run 을 전부 실패로 기록한다. 기록하지 않으면 run 이 대기
            # 상태로 남아 오케스트레이터가 콜백을 계속 기다린다.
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
            # 커넥션 유형을 모르거나 설정 검증에 실패한 경우다. 다시 시도해도 결과가 같아 실패로
            # 기록한다.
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
            # `_drain` 은 run 별 `CollectFailure` 를 직접 처리하므로 여기서 잡히는 것은
            # `open_session` 의 실패다. 이 커넥션의 대기 run 전부에 같은 결과를 기록한다.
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
        """열린 세션 하나로 run 을 계속 선점해 전송하고, 선점할 run 이 없으면 반환한다."""
        while not self._stopping.is_set():
            run = await self._repository.claim_one(
                job_connection_id=job_connection_id, worker_id=worker_id
            )
            if run is None:
                return
            # run 은 산출물 프리픽스만 정한다. 그 아래 파일 이름은 드라이버가 정한다.
            output_prefix = run.output_prefix
            # 첫 바이트를 받기 전에도 진행 중으로 표시한다. 큰 파일은 첫 바이트까지 시간이
            # 걸리는데, 그 사이에 run 이 회수되면 같은 run 을 두 번 전송하기 때문이다.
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
                    # 재시도 대상 오류(원천 과부하, 연결 실패, 시간 초과, 임시 디스크 부족)이면 다시
                    # 예약했는지와 관계없이 워커를 끝내 현재 세션을 닫는다. 남은 run 은 다음
                    # 디스패처 주기에 새 워커가 새 세션으로 처리한다.
                    return
            except Exception as exc:  # noqa: BLE001 (분류하지 않은 예외 하나로 워커가 끝나지 않게 한다)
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
        """run 의 마지막 진행 시각을 기록한다.

        `_Hashing.write` 가 드라이버에 따라 다른 스레드에서 호출하므로 dict 대입 하나만 한다.
        """
        self._progress[run_id] = time.monotonic()

    async def _settle(self, run: CollectRun, code: CollectErrorCode, message: str) -> bool:
        """run 1건의 실패를 처리하고, 호출자가 현재 세션을 닫아야 하는지 반환한다.

        재시도 대상 오류이고 횟수가 남았으면 `collect_retry_delay_seconds * 3**retry_count` 초 뒤로
        다시 예약하고, 아니면 실패로 기록한다. 재시도 대상 오류이면 예약 여부와 관계없이 `True` 다.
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
        """커넥션을 쓸 수 없을 때 지금 선점할 수 있는 대기 run 전부에 같은 결과를 기록한다.

        재시도 대상 오류이면 재시도 횟수를 차감하지 않고 다시 예약한다. 전송을 시도하지 않은 run
        이라, 차감하면 원천이 잠시 응답하지 않는 것만으로 대기 run 전부가 failed 가 되기 때문이다.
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

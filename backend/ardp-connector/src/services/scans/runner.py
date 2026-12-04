"""원천을 탐색해 스캔 항목을 배치로 저장하고, 상태 전이와 취소·종료 중단을 처리한다.

취소와 종료는 태스크를 강제로 끊지 않고 배치를 저장할 때마다 확인한다.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncGenerator
from typing import cast

import asyncpg

from src.config import Settings
from src.domain import Connection, Scan
from src.drivers.base import ScannedItem
from src.drivers.registry import get_driver
from src.enums import ScanStatus
from src.repositories.scans import ScanRepository

#: 스캔 실행 로그의 로거 이름이다. 운영 로그를 검색하는 조건을 유지하기 위해 바꾸지 않는다.
_log = logging.getLogger("connector.scan")


class ScanRunner:
    """스캔을 같은 프로세스의 백그라운드 태스크로 실행하고, 동시 실행 수를 제한한다."""

    def __init__(self, pool: asyncpg.Pool, settings: Settings) -> None:
        self._pool = pool
        self._settings = settings
        # 동시 스캔 수를 제한한다. 제한이 없으면 스캔 10건이 고객 FTP 에 동시에 접속한다.
        self._slots = asyncio.Semaphore(settings.max_concurrent_scans)
        self._tasks: set[asyncio.Task[None]] = set()
        # 서비스 종료 신호다. 종료로 멈춘 스캔은 사용자 취소(cancelled)와 구분해 interrupted 로
        # 기록한다.
        self._stopping = asyncio.Event()

    def launch(self, scan: Scan, connection: Connection, secret: str | None) -> None:
        task = asyncio.create_task(self._run(scan, connection, secret))
        self._tasks.add(task)
        task.add_done_callback(self._on_task_done)

    def _on_task_done(self, task: asyncio.Task[None]) -> None:
        """스캔 태스크를 목록에서 지우고, `_run` 이 처리하지 못한 예외를 로그로 남긴다.

        아무도 태스크 예외를 조회하지 않으면 태스크 객체가 회수될 때까지 예외가 로그에 나타나지
        않는다.
        """
        self._tasks.discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            _log.error("스캔 태스크가 처리되지 않은 예외로 끝났다", exc_info=exc)

    async def wait_idle(self) -> None:
        """모든 스캔 태스크가 끝날 때까지 기다린다. 테스트 전용이며 운영 코드는 호출하지 않는다."""
        while self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    async def stop(self) -> None:
        """종료 신호를 보내고 진행 중인 스캔이 배치 경계에서 멈추기를 기다린다.

        태스크는 취소하지 않고 `scan_shutdown_grace_seconds` 까지만 기다린다. 남은 스캔은 다음 기동
        때 `mark_orphans_interrupted` 가 interrupted 로 바꾼다.
        """
        self._stopping.set()
        pending = tuple(self._tasks)
        if not pending:
            return
        _, still_running = await asyncio.wait(
            pending, timeout=self._settings.scan_shutdown_grace_seconds
        )
        if still_running:
            _log.warning(
                "종료 유예 시간 안에 끝내지 못한 스캔이 %d개 있다. 다음 기동 때 회수된다",
                len(still_running),
            )

    async def _run(
        self,
        scan: Scan,
        connection: Connection,
        secret: str | None,
    ) -> None:
        repository = ScanRepository(self._pool)
        async with self._slots:
            # 슬롯을 기다리는 동안 취소됐을 수 있다. `set_status` 가 running 으로 바꾼 행이 없으면
            # 이미 종료된 스캔이므로 탐색하지 않는다. 진행하면 사용자의 취소를 덮어쓰기 때문이다.
            if await repository.set_status(scan.scan_id, ScanStatus.RUNNING, started=True) is None:
                return
            _log.info(
                "스캔을 시작한다: scan_id=%s connection_id=%s source_path=%s",
                scan.scan_id,
                connection.connection_id,
                scan.source_path,
            )
            try:
                await self._drain(repository, scan, connection, secret)
            except _ScanCancelled:
                _log.info("취소로 끝났다: scan_id=%s", scan.scan_id)
                # `cancel()` 이 항목을 지운 뒤 저장된 마지막 배치까지 지운다. `cancel()` 과 동시에
                # 실행돼도 결과가 같다.
                await repository.clear_items(scan.scan_id)
                return
            except _ScanInterrupted:
                # 서비스 종료로 중단된 경우다. 사용자가 재실행할 수 있도록 failed 가 아니라
                # interrupted 로 기록한다.
                _log.info("종료 신호로 끊겼다: scan_id=%s", scan.scan_id)
                await repository.set_status(
                    scan.scan_id,
                    ScanStatus.INTERRUPTED,
                    error="서비스가 종료되어 스캔이 중단됐다. 다시 실행하면 된다",
                    finished=True,
                )
                return
            except Exception as exc:  # noqa: BLE001 (예외 종류와 관계없이 스캔 실패로 기록한다)
                # 스택 트레이스를 남긴다. 없으면 원천 문제와 커넥터 코드의 버그를 구분할 수 없다.
                _log.exception("실패로 끝났다: scan_id=%s", scan.scan_id)
                await repository.set_status(
                    scan.scan_id,
                    ScanStatus.FAILED,
                    error=f"{type(exc).__name__}: {exc}",
                    finished=True,
                )
                return

            done = await repository.set_status(scan.scan_id, ScanStatus.DONE, finished=True)
            _log.info(
                "정상으로 끝났다: scan_id=%s item_count=%s",
                scan.scan_id,
                done.item_count if done is not None else None,
            )

    async def _drain(
        self,
        repository: ScanRepository,
        scan: Scan,
        connection: Connection,
        secret: str | None,
    ) -> None:
        """드라이버의 탐색 결과를 받아 배치로 저장하고, 배치 경계마다 취소와 종료를 확인한다.

        버퍼는 `scan_batch_size` 개가 차거나 마지막 저장 후 `scan_flush_seconds` 가 지나면 저장한다.
        """
        driver = get_driver(connection.connection_type)
        config = driver.config_model.model_validate(connection.config)

        buffer: list[ScannedItem] = []
        seen = 0
        last_flush = time.monotonic()

        async def flush() -> None:
            """버퍼의 항목을 저장하고, 버퍼가 비어 있어도 마지막 저장 시각을 갱신한다.

            시각을 갱신하지 않으면 다음 항목이 올 때 `too_long` 이 이미 참이라 1건짜리 배치가
            이어진다.
            """
            nonlocal buffer, last_flush
            if buffer:
                # 항목 저장과 진행 건수 갱신은 `insert_items` 안에서 한 트랜잭션으로 처리한다.
                await repository.insert_items(scan.scan_id, buffer)
                buffer = []
            last_flush = time.monotonic()

        async def raise_if_stopped() -> None:
            """탐색을 멈춰야 하면 예외를 낸다. 서비스 종료와 사용자 취소는 다른 예외로 구분한다.

            종료 신호를 먼저 확인한다. 종료 중이면 DB 에서 취소 여부를 조회할 필요가 없다.
            스캔 행이 삭제된 경우도 취소로 처리한다.
            """
            if self._stopping.is_set():
                raise _ScanInterrupted
            current = await repository.get(scan.scan_id)
            if current is None or current.status is ScanStatus.CANCELLED:
                raise _ScanCancelled

        # `async for` 대신 `anext` 를 제한 시간과 함께 기다린다. 원천이 항목을 보내지 않는 동안에도
        # 취소와 종료를 확인하기 위해서다. `cast` 는 타입 검사기가 `aclose` 를 알게 하기 위해서다.
        iterator = cast(
            AsyncGenerator[ScannedItem, None],
            driver.walk(
                config,
                secret,
                path=scan.source_path,
                max_depth=self._settings.scan_max_depth,
                timeout_seconds=self._settings.source_timeout_seconds,
            ),
        )
        waiting: asyncio.Task[ScannedItem] | None = None
        try:
            while True:
                if waiting is None:
                    waiting = asyncio.ensure_future(anext(iterator))

                done, _ = await asyncio.wait({waiting}, timeout=self._settings.scan_flush_seconds)

                if not done:
                    # 제한 시간 안에 항목이 오지 않은 경우다. 이때도 저장과 중단 여부를 확인한다.
                    await flush()
                    await raise_if_stopped()
                    continue

                try:
                    item = waiting.result()
                except StopAsyncIteration:
                    break
                finally:
                    waiting = None

                seen += 1
                if seen > self._settings.scan_max_items:
                    # 버퍼의 항목을 먼저 저장한다. 바로 예외를 내면 버퍼의 항목이 저장되지 않는다.
                    await flush()
                    # 상한을 넘기면 결과를 잘라 done 으로 끝내지 않고, 예외를 내 failed 로 기록한다.
                    raise RuntimeError(
                        f"항목 상한({self._settings.scan_max_items})을 넘었다. "
                        f"경로를 좁히거나 ARDP_CONNECTOR_SCAN_MAX_ITEMS 를 올린다"
                    )

                buffer.append(item)
                too_many = len(buffer) >= self._settings.scan_batch_size
                too_long = time.monotonic() - last_flush >= self._settings.scan_flush_seconds
                if too_many or too_long:
                    await flush()
                    await raise_if_stopped()
        finally:
            # 대기 중인 `anext` 태스크를 취소하고 끝나기를 기다린 뒤 제너레이터를 닫는다. 순서를
            # 바꾸면 `aclose` 가 실행 중인 제너레이터를 닫으려 해 RuntimeError 가 난다.
            if waiting is not None and not waiting.done():
                waiting.cancel()
                with contextlib.suppress(BaseException):
                    await waiting
            with contextlib.suppress(Exception):
                await iterator.aclose()

        await flush()
        await raise_if_stopped()


class _ScanCancelled(Exception):
    """사용자가 스캔을 취소했거나 스캔 행이 삭제됐음을 알리는 내부 예외다."""


class _ScanInterrupted(Exception):
    """서비스 종료로 스캔을 중단했음을 알리는 내부 예외다. 상태는 interrupted 로 기록한다."""

"""스캔 유즈케이스. 원천을 실제로 탐색하는 것은 아래 ScanRunner 가 한다."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncGenerator
from typing import cast

import asyncpg

from connector.config import Settings
from connector.domain import Connection, Page, Scan
from connector.drivers.base import ScannedItem
from connector.drivers.registry import get_driver
from connector.enums import ScanStatus
from connector.errors import InvalidQuery, NotFound, ScanAlreadyRunning, ScanNotCancellable
from connector.repositories.scans import ScanRepository
from connector.services.connections import ConnectionService

#: 함수 안에서 만들지 않는다. 호출할 때마다 조회가 발생한다.
_log = logging.getLogger("connector.scan")


class ScanService:
    def __init__(
        self,
        repository: ScanRepository,
        connections: ConnectionService,
        runner: ScanRunner | None = None,
    ) -> None:
        self._repository = repository
        self._connections = connections
        self._runner = runner

    async def start(self, *, connection_id: int, source_path: str | None) -> Scan:
        """요청을 접수하기만 한다. **커넥션 상태가 error 여도 거절하지 않는다.**
        상태는 경고일 뿐 차단 조건이 아니기 때문이다 (spec 11장).
        """
        connection = await self._connections.get(connection_id)

        driver = get_driver(connection.connection_type)
        config = driver.config_model.model_validate(connection.config)
        # **어디부터 탐색할지는 드라이버가 정한다.** 서비스가 base_path 라는
        # 이름을 아는 순간 유형별 분기가 여기에 생긴다 (Step 3b).
        resolved = driver.resolve_path(config, source_path)

        scan = await self._repository.insert(connection_id=connection_id, source_path=resolved)
        if self._runner is not None:
            secret = await self._connections.secret_of(connection_id)
            self._runner.launch(scan, connection, secret)
        return scan

    async def get(self, scan_id: int) -> Scan:
        scan = await self._repository.get(scan_id)
        if scan is None:
            raise NotFound(f"스캔을 찾지 못했다: {scan_id}")
        return scan

    async def cancel(self, scan_id: int) -> Scan:
        """status 를 바꾸고 그때까지 저장된 항목을 지운다.

        루프는 배치 경계에서 그 status 를 보고 스스로 멈춘다 (설계 ① §12, ③ §1).
        조건부 UPDATE 가 지면 없는 스캔은 404, 이미 cancelled 면 200, 그 밖의
        끝난 상태면 409 다 (docs/contract/api.md).
        """
        cancelled = await self._repository.cancel(scan_id)
        if cancelled is not None:
            return cancelled

        # 조건부 UPDATE 가 갱신에 실패했다. 없는 스캔이거나 이미 끝난 스캔이다.
        current = await self.get(scan_id)  # 없으면 여기서 404 가 발생한다
        if current.status is ScanStatus.CANCELLED:
            # 요청한 상태가 이미 됐다. 두 번 눌러도, 겹쳐 불러도 같은 답이다 (spec §12).
            return current
        raise ScanNotCancellable(f"이미 끝난 스캔이라 취소할 수 없다 ({current.status}): {scan_id}")

    async def list_items(
        self,
        scan_id: int,
        *,
        q: str = "",
        include_archives: bool = False,
        page: int = 1,
        size: int = 10,
    ) -> tuple[Page, int]:
        await self.get(scan_id)  # 없으면 404
        items, total = await self._repository.list_items(
            scan_id, q=q, include_archives=include_archives, page=page, size=size
        )
        selected = await self._repository.selected_count(scan_id)
        return Page(items=items, page=page, size=size, total=total), selected

    async def set_selection(
        self,
        scan_id: int,
        *,
        is_selected: bool,
        item_ids: list[int] | None,
        q: str,
        include_archives: bool,
    ) -> tuple[int, int]:
        await self.get(scan_id)
        changed = await self._repository.set_selection(
            scan_id,
            is_selected=is_selected,
            item_ids=item_ids,
            q=q,
            include_archives=include_archives,
        )
        return changed, await self._repository.selected_count(scan_id)

    async def rerun(self, scan_id: int) -> tuple[Scan, int]:
        """새 스캔 행을 만든다. 이전 스캔의 기록은 그대로 남는다 (설계 ① §7).

        이전 스캔의 선택 상태는 옮기지 않는다. 동시에 들어온 재실행 두 건은 둘 다
        통과할 수 있다 (설계 ① §18 의 미정 항목).
        """
        previous = await self.get(scan_id)
        if previous.status in (ScanStatus.QUEUED, ScanStatus.RUNNING):
            raise ScanAlreadyRunning(f"이미 실행 대기 중이거나 도는 스캔이다: {scan_id}")

        connection = await self._connections.get(previous.connection_id)
        fresh = await self._repository.insert(
            connection_id=previous.connection_id, source_path=previous.source_path
        )
        if self._runner is not None:
            secret = await self._connections.secret_of(previous.connection_id)
            self._runner.launch(fresh, connection, secret)
        return fresh, previous.scan_id

    async def list_scans(
        self,
        *,
        scan_ids: list[int] | None = None,
        connection_id: int | None = None,
        source_path: str = "",
        status: str = "",
        page: int = 1,
        size: int = 10,
    ) -> Page:
        if status and status not in {s.value for s in ScanStatus}:
            known = ", ".join(sorted(s.value for s in ScanStatus))
            raise InvalidQuery(f"모르는 status 다: {status} (아는 것: {known})")
        items, total = await self._repository.list_scans(
            scan_ids=scan_ids,
            connection_id=connection_id,
            source_path=source_path,
            status=status,
            page=page,
            size=size,
        )
        return Page(items=items, page=page, size=size, total=total)

    async def delete(self, scan_id: int) -> None:
        if not await self._repository.delete(scan_id):
            raise NotFound(f"스캔을 찾지 못했다: {scan_id}")


class ScanRunner:
    """스캔을 같은 프로세스의 백그라운드 태스크로 실행한다 (설계 ① §12)."""

    def __init__(self, pool: asyncpg.Pool, settings: Settings) -> None:
        self._pool = pool
        self._settings = settings
        # 동시 스캔 수를 제한한다. 없으면 Source 10개가 고객 FTP 에 동시에 붙는다.
        self._slots = asyncio.Semaphore(settings.max_concurrent_scans)
        self._tasks: set[asyncio.Task[None]] = set()
        # 서비스 종료 신호. 사용자가 누른 취소와 다른 사건이라 상태도 다르게 남긴다.
        self._stopping = asyncio.Event()

    def launch(self, scan: Scan, connection: Connection, secret: str | None) -> None:
        task = asyncio.create_task(self._run(scan, connection, secret))
        self._tasks.add(task)
        task.add_done_callback(self._on_task_done)

    def _on_task_done(self, task: asyncio.Task[None]) -> None:
        """`_run` 을 벗어난 예외는 여기에서만 잡힌다. 잡지 않으면 asyncio 가
        예외를 그대로 묻어 버린다 (`Task exception was never retrieved`).
        """
        self._tasks.discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            _log.error("스캔 태스크가 처리되지 않은 예외로 끝났다", exc_info=exc)

    async def wait_idle(self) -> None:
        """테스트가 모든 스캔이 끝날 때까지 기다리는 자리다. 운영 코드는 부르지 않는다."""
        while self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    async def stop(self) -> None:
        """종료 신호를 보내고 진행 중인 스캔이 스스로 멈추기를 기다린다 (설계 ③ §1).

        기다리는 데 상한(scan_shutdown_grace_seconds)을 둔다. 넘긴 것은 그대로 두고,
        다음 기동 때 mark_orphans_interrupted 가 회수한다.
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
            # 슬롯을 기다리는 동안 취소됐을 수 있다. 0행이면 이미 끝난 상태이므로
            # 그대로 쓰면 사용자의 취소를 덮어쓴다.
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
                # 취소를 알아차리기 전에 한 번 더 들어간 항목을 지운다.
                # cancel() 과 겹쳐 불러도 멱등이다 (설계 ① §12).
                await repository.clear_items(scan.scan_id)
                return
            except _ScanInterrupted:
                # 사용자의 취소와 다른 사건이라 상태도 다르다. 다시 실행하면 된다는 뜻이다.
                _log.info("종료 신호로 끊겼다: scan_id=%s", scan.scan_id)
                await repository.set_status(
                    scan.scan_id,
                    ScanStatus.INTERRUPTED,
                    error="서비스가 종료되어 스캔이 중단됐다. 다시 실행하면 된다",
                    finished=True,
                )
                return
            except Exception as exc:  # noqa: BLE001 (어떤 예외든 스캔 실패로 기록한다)
                # **스택 트레이스가 없으면 원천의 문제와 우리 코드의 버그를 구분할 수 없다.**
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
        """500개가 차거나 5초가 지나거나, 먼저 오는 시점에 버퍼를 비운다 (설계 ① §12)."""
        driver = get_driver(connection.connection_type)
        config = driver.config_model.model_validate(connection.config)

        buffer: list[ScannedItem] = []
        seen = 0
        last_flush = time.monotonic()

        async def flush() -> None:
            """버퍼를 적재한다. 비어 있어도 시각은 갱신한다.

            안 하면 다음 항목이 올 때 too_long 이 이미 참이라 1건짜리 배치가 이어진다.
            """
            nonlocal buffer, last_flush
            if buffer:
                # 적재와 진행도 갱신이 한 트랜잭션이다. insert_items 안에서 끝난다.
                await repository.insert_items(scan.scan_id, buffer)
                buffer = []
            last_flush = time.monotonic()

        async def raise_if_stopped() -> None:
            """멈춰야 하는지 확인한다. 취소와 종료는 다른 사건이라 예외도 다르다.

            종료를 먼저 본다. 종료 중이면 취소 여부를 DB 에 다시 물을 이유가 없다.
            행이 사라진 것도 멈추라는 뜻이다.
            """
            if self._stopping.is_set():
                raise _ScanInterrupted
            current = await repository.get(scan.scan_id)
            if current is None or current.status is ScanStatus.CANCELLED:
                raise _ScanCancelled

        # async for 대신 이터레이터를 직접 든다. 항목이 안 와도 주기적으로 제어권이
        # 넘어와야 취소와 종료를 확인할 수 있다. cast 로 aclose 를 드러낸다.
        # 근거는 설계 ③ §2.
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
                    # 항목이 오지 않아도 여기로 온다. 이 구조를 쓰는 이유가 그것이다.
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
                    # 버퍼에 담긴 것은 버리지 않는다. 바로 raise 하면 흔적 없이 사라진다.
                    await flush()
                    # 조용히 잘라내지 않는다 (설계 ① §5).
                    raise RuntimeError(
                        f"항목 상한({self._settings.scan_max_items})을 넘었다. "
                        f"경로를 좁히거나 CONNECTOR_SCAN_MAX_ITEMS 를 올린다"
                    )

                buffer.append(item)
                too_many = len(buffer) >= self._settings.scan_batch_size
                too_long = time.monotonic() - last_flush >= self._settings.scan_flush_seconds
                if too_many or too_long:
                    await flush()
                    await raise_if_stopped()
        finally:
            # 취소를 먼저 기다린 뒤에 닫는다. 순서를 바꾸면 이미 실행 중인
            # 제너레이터라는 오류가 난다. 남는 한계는 설계 ③ §3.
            if waiting is not None and not waiting.done():
                waiting.cancel()
                with contextlib.suppress(BaseException):
                    await waiting
            with contextlib.suppress(Exception):
                await iterator.aclose()

        await flush()
        await raise_if_stopped()


class _ScanCancelled(Exception):
    """사용자가 취소를 눌렀다. 배치 경계에서 루프가 스스로 멈춘다."""


class _ScanInterrupted(Exception):
    """서비스가 종료 신호를 보냈다. 사용자의 취소와는 다른 사건이라 상태도 다르게 기록한다."""

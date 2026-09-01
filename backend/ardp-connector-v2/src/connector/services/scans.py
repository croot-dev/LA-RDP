"""스캔 유즈케이스. 실제로 훑는 것은 여기 ScanRunner 가 한다."""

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

#: 함수 안에서 만들지 않는다 — 호출마다 조회가 돈다.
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
        """접수만 한다. **커넥션 상태가 error 여도 거절하지 않는다** —
        상태는 경고이지 차단이 아니다 (spec 11장).
        """
        connection = await self._connections.get(connection_id)

        driver = get_driver(connection.connection_type)
        config = driver.config_model.model_validate(connection.config)
        # **어디부터 보나는 드라이버가 말한다.** 서비스가 base_path 라는 «이름»을
        # 아는 순간 유형별 분기가 여기 생긴다 (Step 3b).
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
        """**협조적 취소.** status 를 쓰고 그때까지 쌓인 항목을 지운다 — 루프는
        배치 경계에서 그 status 를 보고 스스로 멈춘다 (사용자 결정, spec §11).

        태스크를 강제 종료하지 «않는» 이유 — `walk` 의 대부분은
        `asyncio.to_thread` 안에서 돈다. 태스크를 취소해도 **그 스레드는 안 멈춘다**
        (소켓 타임아웃이 끝낼 때까지 계속 돈다). 그러니 강제 종료는 반응을 빠르게
        만들지도 못하면서 「어디서 멈췄나」만 알 수 없게 만든다.
        배치 경계는 «정해진» 자리라 멈춘 뒤 개수와 행이 서로 맞는다.

        **조건부 UPDATE 가 지면 그것을 «말한다».** 진 경우는 셋으로 갈린다.

        - 없는 스캔 → 404 (`NotFound`)
        - 이미 `cancelled` → 200, 그 행 그대로. 멱등이다.
        - `done` · `failed` · `interrupted` → 409 (`ScanNotCancellable`)

        마지막을 200 으로 두면 화면이 「취소됐다」와 「너무 늦었다」를 구분하지
        못한다. 항목이 적은 원천은 스캔이 0.3초에 끝나므로 그 구분이 필요한
        상황이 «자주» 온다.
        """
        cancelled = await self._repository.cancel(scan_id)
        if cancelled is not None:
            return cancelled

        # 조건부 UPDATE 가 «졌다» — 없는 스캔이거나 이미 끝난 스캔이다.
        current = await self.get(scan_id)  # 없으면 여기서 404 가 난다
        if current.status is ScanStatus.CANCELLED:
            # 부탁한 상태가 이미 됐다. 두 번 눌러도, 겹쳐 불러도 같은 답이다 (spec §12).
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
        """**새 스캔을 만든다.** 이전 관찰은 그대로 남는다 (spec 7장).

        같은 행을 갈아엎으면 그것을 쓴 Job 의 작업내역이 사라진다 —
        「그 Job 이 그때 무엇으로 돌았나」에 아무도 답할 수 없게 된다.

        **이전 스캔의 선택은 옮겨 담지 않는다.** `is_selected` 기본값이
        `true` 라 새 행의 항목은 전부 선택된 상태로 시작한다 (사용자 결정, spec 7장).

        **동시에 온 두 재실행은 «둘 다» 통과할 수 있다.** 여기서 쓰는 것은
        검사한 행이 아니라 새 행이라 조건부 UPDATE 로 만들 수 없고, 부분 유니크
        인덱스는 「같은 경로여도 공유하지 않는다」(§7)와 부딪힌다. 설계 §18 의 미정이다.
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
    """스캔을 «같은 프로세스»의 백그라운드 태스크로 돌린다.

    별도 워커도 큐도 두지 않는 이유 — 스캔은 바이트를 옮기지 않고 목록만
    만들므로 CPU 를 거의 안 쓰고, 대부분의 시간은 원천의 응답을 기다리는 I/O 다.
    """

    def __init__(self, pool: asyncpg.Pool, settings: Settings) -> None:
        self._pool = pool
        self._settings = settings
        # **`ConnectionRepository` 를 받지 않는다.** 비밀번호 조회는 이미
        # `ScanService.start` 에서 끝나고 러너는 «평문 비밀번호»를 인자로 받는다.
        # 안 쓰는 것을 받아 두면 읽는 사람이 「여기서 뭔가 더 조회하나」를 찾게 된다.
        # Source 를 열 개 추가하면 열 개가 동시에 고객의 운영 FTP 를 두드린다.
        self._slots = asyncio.Semaphore(settings.max_concurrent_scans)
        self._tasks: set[asyncio.Task[None]] = set()
        # 서비스가 내려간다는 신호다 — 사용자가 누른 취소와는 다른 사건이라
        # 별도로 둔다. _drain 이 배치 경계에서 이 이벤트도 함께 본다.
        self._stopping = asyncio.Event()

    def launch(self, scan: Scan, connection: Connection, secret: str | None) -> None:
        task = asyncio.create_task(self._run(scan, connection, secret))
        self._tasks.add(task)
        task.add_done_callback(self._on_task_done)

    def _on_task_done(self, task: asyncio.Task[None]) -> None:
        """`_run` 을 벗어난 예외는 여기서만 잡힌다 — 안 잡으면 asyncio 가
        조용히 삼킨다 (`Task exception was never retrieved`).
        """
        self._tasks.discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            _log.error("스캔 태스크가 처리되지 않은 예외로 끝났다", exc_info=exc)

    async def wait_idle(self) -> None:
        """테스트가 「다 돌 때까지」를 기다리는 자리. 운영 코드는 안 부른다."""
        while self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    async def stop(self) -> None:
        """종료 신호를 보내고, 진행 중인 스캔이 스스로 멈추기를 기다린다.

        태스크를 강제로 끝내지 않는다 — cancel() 을 쓰면 CancelledError 가
        BaseException 이라 _run 의 except Exception 을 지나쳐 나가고,
        그 행은 running 인 채로 남는다. 대신 이벤트를 켜 두면 _drain 이
        배치 경계에서 그것을 보고 스스로 INTERRUPTED 를 남긴 뒤 끝난다.

        기다리는 데도 상한(scan_shutdown_grace_seconds)을 둔다 — 없으면
        원천이 안 죽는 스캔 하나가 서비스 종료 자체를 막는다. 상한을 넘겨도
        못 끝난 것은 그냥 두고 넘어간다. 다음 기동 때 mark_orphans_interrupted
        가 같은 뜻으로 회수하므로 두 장치가 겹치는 것은 문제가 아니다.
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
                "종료 유예 시간 안에 못 끝낸 스캔이 %d개 있다 — 다음 기동 때 회수된다",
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
            # **슬롯을 기다리는 «동안» 취소됐을 수 있다.** 기본값이 4 라 다섯 번째
            # 스캔은 몇 분을 기다린다 — 좁은 틈이 아니라 넓은 창이다.
            # 조건부 UPDATE 가 0행이면 이미 끝난 상태다. 그때 그냥 쓰면 사용자의
            # 취소를 덮어쓰고 원천을 끝까지 훑는다.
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
                # 상태는 취소한 쪽이 이미 써 두었다. 여기가 «마지막»이라 결과가
                # 확정된다 — 취소를 알아차리기 전 배치 경계에서 한 번 더 들어간
                # 항목이 있으면 여기서 지운다 (cancel() 과 겹쳐도 멱등이다).
                await repository.clear_items(scan.scan_id)
                return
            except _ScanInterrupted:
                # 사용자의 취소와 다른 사건이므로 남기는 상태도 다르다 —
                # mark_orphans_interrupted 가 재시작 뒤에 쓰는 것과 같은 뜻이다.
                # 끊겼으니 다시 실행하면 된다는 뜻이다.
                _log.info("종료 신호로 끊겼다: scan_id=%s", scan.scan_id)
                await repository.set_status(
                    scan.scan_id,
                    ScanStatus.INTERRUPTED,
                    error="서비스가 종료되어 스캔이 끊겼다 — 다시 실행한다",
                    finished=True,
                )
                return
            except Exception as exc:  # noqa: BLE001 — 무엇이든 「스캔 실패」로 기록한다
                # **스택이 없으면 원천 문제와 우리 버그를 못 가른다.**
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
        """**500개가 차거나 5초가 지나거나, 먼저 오는 쪽**으로 비운다 (spec 12장).

        개수 하나로만 정하면 작은 원천에서 진행률이 끝까지 0 이고 취소도 안 듣는다.
        시간 하나로만 정하면 큰 원천에서 5초 동안 쌓인 것이 메모리를 채운다.
        """
        driver = get_driver(connection.connection_type)
        config = driver.config_model.model_validate(connection.config)

        buffer: list[ScannedItem] = []
        seen = 0
        last_flush = time.monotonic()

        async def flush() -> None:
            """버퍼를 적재한다. 비어 있어도 시각은 갱신한다.

            시각을 안 갱신하면 다음 항목이 올 때 이미 too_long 이 참이라
            한 건짜리 배치가 계속 만들어진다.
            """
            nonlocal buffer, last_flush
            if buffer:
                # 적재와 진행도 갱신이 한 트랜잭션이다 — insert_items 안에서 끝난다.
                await repository.insert_items(scan.scan_id, buffer)
                buffer = []
            last_flush = time.monotonic()

        async def raise_if_stopped() -> None:
            """멈춰야 하는지 본다. 취소와 종료는 다른 사건이라 다른 예외로 가른다.

            종료 쪽을 먼저 본다 — 서비스가 내려가는 중이면 굳이 DB 를 한 번 더
            왕복해 취소 여부를 물을 이유가 없다.

            행이 사라진 것도 멈추라는 뜻이다. 쓸 곳이 없는데 원천을 계속
            두드릴 이유가 없다.
            """
            if self._stopping.is_set():
                raise _ScanInterrupted
            current = await repository.get(scan.scan_id)
            if current is None or current.status is ScanStatus.CANCELLED:
                raise _ScanCancelled

        # async for 는 walk 이 항목을 하나도 안 내보내는 동안 소비자에게 제어를
        # 돌려주지 않는다 — 디렉터리만 있고 파일이 없는 원천을 훑으면 취소도
        # 항목 상한도 거기서 멈춰 서 버린다. 이터레이터를 직접 쥐고 다음 항목을
        # 기다리는 데 scan_flush_seconds 상한을 두면, 항목이 안 와도 그 시간마다
        # 한 번씩 제어가 돌아와 취소와 종료를 확인할 수 있다.
        #
        # Driver 프로토콜은 walk 의 반환 타입을 AsyncIterator 로만 선언한다
        # (aclose 를 요구하지 않는다). 실제 구현은 전부 async generator 함수라
        # aclose 가 있다 — 벗어날 때 바로 닫으려면 그 사실이 필요하므로 여기서
        # 명시한다. __aiter__() 를 다시 부르지 않는 이유는 AsyncGenerator 의
        # __aiter__ 가 AsyncIterator 를 돌려주도록 선언돼 있어 그 순간
        # aclose 가 타입에서 다시 빠지기 때문이다.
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
                    # 항목이 안 와도 여기로 온다 — 이 구조를 쓰는 이유가 그것이다.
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
                    # 이미 본 것은 버리지 않는다. 여기서 그냥 raise 하면 버퍼에
                    # 담긴 것(최대 batch_size - 1 개)이 흔적 없이 사라진다. 스캔은
                    # 어차피 FAILED 로 끝나지만, 본 것을 적어 두는 것은 그것과
                    # 별개다.
                    await flush()
                    # 조용히 자르지 않는다 — 237개라고 말하면 그것은 거짓말이다.
                    raise RuntimeError(
                        f"항목 상한을 넘었다 ({self._settings.scan_max_items}) — "
                        f"경로를 좁히거나 CONNECTOR_SCAN_MAX_ITEMS 를 올린다"
                    )

                buffer.append(item)
                too_many = len(buffer) >= self._settings.scan_batch_size
                too_long = time.monotonic() - last_flush >= self._settings.scan_flush_seconds
                if too_many or too_long:
                    await flush()
                    await raise_if_stopped()
        finally:
            # 취소한 작업을 곧바로 aclose() 하면 이미 실행 중인 제너레이터라는
            # 오류가 난다. 먼저 취소를 기다려 제너레이터가 자기 CancelledError 를
            # 관측하고 자신의 finally 를 지나가게 한 다음에 닫는다 — 그래야
            # FtpDriver.walk 의 연결 정리가 바로 일어난다.
            #
            # 한계가 하나 남는다. FtpDriver.walk 은 asyncio.to_thread 로 소켓
            # 입출력을 스레드에 맡긴다. 여기서 태스크를 취소해도 그 스레드
            # 자체는 멈추지 않는다 — 소켓 타임아웃(source_timeout_seconds)이
            # 끝낼 때까지 계속 돈다. 그래서 취소에 대한 응답(status 갱신)은
            # 곧바로 오지만, 연결이 실제로 정리되는 데는 최대
            # source_timeout_seconds 가 더 걸릴 수 있다.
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
    """서비스가 종료 신호를 보냈다. 사용자의 취소와는 다른 사건이라 상태도 다르게 남는다."""
